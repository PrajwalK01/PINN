#!/usr/bin/env python3
"""PINN for data-efficient quadrotor dynamics + wind estimation (translation model).

Run:  python pinn_quadrotor.py            (full experiment)
      python pinn_quadrotor.py --quick    (fast smoke test)
Outputs go to ./results and ./figures
"""
import argparse, json, os, time
import numpy as np
import torch
import torch.nn as nn
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# ---------------------------------------------------------------- constants
G, DT, K = 9.81, 0.05, 10          # gravity, time step (s), history window (steps)
VS, AS, WS = 3.0, 5.0, 3.0          # normalisation scales: velocity, accel, wind
KD_TRUE, KQ_TRUE = 0.5, 0.02        # true linear drag; quadratic drag (unmodelled)
SIG_V, SIG_A = 0.005, 0.05          # sensor noise: velocity, acceleration
GV = np.array([0.0, 0.0, -G])
GV_T = torch.tensor(GV, dtype=torch.float32)
torch.set_num_threads(max(1, os.cpu_count() or 1))


# ---------------------------------------------------------------- physics
def thrust_np(u):                    # u = (T, roll, pitch), mass = 1 kg, yaw = 0
    T, ph, th = u[..., 0], u[..., 1], u[..., 2]
    return np.stack([T * np.sin(th) * np.cos(ph), -T * np.sin(ph), T * np.cos(th) * np.cos(ph)], -1)


def thrust_t(u):
    T, ph, th = u[..., 0], u[..., 1], u[..., 2]
    return torch.stack([T * torch.sin(th) * torch.cos(ph), -T * torch.sin(ph), T * torch.cos(th) * torch.cos(ph)], -1)


# ---------------------------------------------------------------- simulator
def make_wind(n, rng, std, gusts):
    tau = 5.0
    w = np.zeros((n, 3))
    w[0] = rng.normal(0, std, 3)
    sig = std * np.sqrt(2 / tau)
    for t in range(1, n):
        w[t] = w[t - 1] - w[t - 1] / tau * DT + sig * np.sqrt(DT) * rng.normal(size=3)
    if gusts:
        for _ in range(3):
            t0 = rng.integers(0, n - 40)
            bump = 0.5 * (1 - np.cos(2 * np.pi * np.arange(40) / 40))
            w[t0:t0 + 40] += bump[:, None] * rng.normal(0, 1.5 * std, 3)
    return w


def make_controls(n, rng):
    t = np.arange(n) * DT

    def sig(amp):
        s = 0
        for _ in range(3):
            s = s + rng.uniform(0.3, 1) * np.sin(2 * np.pi * rng.uniform(0.05, 0.4) * t + rng.uniform(0, 6.28))
        return amp * s / 2
    return np.stack([G * (1 + sig(0.15)), sig(0.15), sig(0.15)], -1)


def simulate(n, rng, wind_std, gusts=False):
    u = make_controls(n, rng)
    w = make_wind(n, rng, wind_std, gusts) if wind_std > 0 else np.zeros((n, 3))
    v, a = np.zeros((n, 3)), np.zeros((n, 3))
    v[0] = rng.normal(0, 0.3, 3)
    for t in range(n):
        va = v[t] - w[t]
        a[t] = GV + thrust_np(u[t]) - KD_TRUE * va - KQ_TRUE * np.linalg.norm(va) * va
        if t < n - 1:
            v[t + 1] = v[t] + a[t] * DT
    return dict(v=v, vm=v + rng.normal(0, SIG_V, v.shape), u=u, a=a,
                am=a + rng.normal(0, SIG_A, a.shape), w=w)


def make_set(nt, n, seed, wind_std, gusts=False):
    rng = np.random.default_rng(seed)
    trs = [simulate(n, rng, wind_std, gusts) for _ in range(nt)]
    return {k: torch.tensor(np.stack([t[k] for t in trs]), dtype=torch.float32) for k in trs[0]}


# ---------------------------------------------------------------- features
def ufeat(u):
    return torch.stack([(u[..., 0] - G) / G * 5, u[..., 1] * 5, u[..., 2] * 5], -1)


def feat(v, u):
    return torch.cat([v / VS, ufeat(u)], -1)


def build(D):
    """Add feature windows. Window j covers raw steps j..j+K-1, target time t=j+K-1."""
    FE = feat(D["vm"], D["u"])                                   # [nt, n, 6]
    win = FE.unfold(1, K, 1).permute(0, 1, 3, 2).reshape(FE.shape[0], -1, 6 * K)
    D = dict(D)
    D.update(FE=FE, WIN=win, Vm=D["vm"][:, K - 1:], U=D["u"][:, K - 1:],
             Am=D["am"][:, K - 1:], W=D["w"][:, K - 1:])
    return D


def subset(D, nt):
    return {k: v[:nt] for k, v in D.items()}


# ---------------------------------------------------------------- models
class Net(nn.Module):
    def __init__(self, nout, h=128):
        super().__init__()
        self.f = nn.Sequential(nn.Linear(6 * K, h), nn.Tanh(), nn.Linear(h, h), nn.Tanh(), nn.Linear(h, nout))

    def forward(self, x):
        return self.f(x)


class LSTMNet(nn.Module):
    def __init__(self, h=64):
        super().__init__()
        self.rnn = nn.LSTM(6, h, batch_first=True)
        self.head = nn.Linear(h, 3)

    def forward(self, x, state=None):
        o, s = self.rnn(x, state)
        return self.head(o) * AS, s


def chunks(D, B, L):
    Nt, Nw = D["WIN"].shape[:2]
    i = torch.randint(0, Nt, (B, 1)).expand(-1, L)
    s = torch.randint(0, Nw - L + 1, (B, 1))
    return i, s + torch.arange(L)[None]


def fit_kd_calm(calm):
    """System-ID of linear drag from a calm-air flight (w = 0): r = a - g - thrust = -kd v."""
    r = calm["am"] - GV_T - thrust_t(calm["u"])
    return float(-(r * calm["vm"]).sum() / (calm["vm"] ** 2).sum())


def train(D, kind, kd, iters, seed, lam_p=1.0, lam_s=5.0, lam_m=0.01):
    torch.manual_seed(seed)
    if kind == "lstm":
        net = LSTMNet()
    else:
        net = Net(6 if kind == "pinn" else 3)
    opt = torch.optim.Adam(net.parameters(), lr=2e-3)
    sch = torch.optim.lr_scheduler.CosineAnnealingLR(opt, iters)
    for _ in range(iters):
        if kind == "lstm":
            Nt, n = D["FE"].shape[:2]
            L = K + 30
            i = torch.randint(0, Nt, (32, 1)).expand(-1, L)
            s = torch.randint(0, n - L + 1, (32, 1)) + torch.arange(L)[None]
            a, _ = net(D["FE"][i, s])
            loss = ((a[:, K - 1:] - D["am"][i, s][:, K - 1:]) ** 2).mean()
        else:
            i, t = chunks(D, 32, 32)
            out = net(D["WIN"][i, t])
            a = out[..., :3] * AS
            loss = ((a - D["Am"][i, t]) ** 2).mean()
            if kind == "pinn":
                w = out[..., 3:] * WS
                res = a - (GV_T + thrust_t(D["U"][i, t]) - kd * (D["Vm"][i, t] - w))
                loss = loss + lam_p * (res ** 2).mean() + lam_s * ((w[:, 1:] - w[:, :-1]) ** 2).mean() \
                    + lam_m * (w ** 2).mean()
        opt.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(net.parameters(), 5.0)
        opt.step()
        sch.step()
    return net


# ---------------------------------------------------------------- evaluation
@torch.no_grad()
def rollout(D, kind, net=None, kd=None, H=40, stride=60):
    """Autoregressive velocity rollout. Returns RMSE per horizon step (m/s)."""
    Nt, n = D["vm"].shape[:2]
    pairs = [(i, s) for i in range(Nt) for s in range(K - 1, n - H - 1, stride)]
    tr = torch.tensor([p[0] for p in pairs])
    s0 = torch.tensor([p[1] for p in pairs])
    v = D["vm"][tr, s0]
    win = torch.stack([D["FE"][tr, s0 - K + 1 + j] for j in range(K)], 1)   # [B,K,6]
    state = None
    if kind == "lstm":
        a, state = net(win)
        a = a[:, -1]
    err = []
    for h in range(H):
        u = D["u"][tr, s0 + h]
        if kind == "sysid":
            a = GV_T + thrust_t(u) - kd * v
        elif kind == "mlp":
            a = net(win.reshape(len(tr), -1))[..., :3] * AS
        elif kind == "pinn":      # wind enters through the known drag channel
            w_hat = net(win.reshape(len(tr), -1))[..., 3:] * WS
            a = GV_T + thrust_t(u) - kd * (v - w_hat)
        v = v + a * DT
        err.append(((v - D["v"][tr, s0 + h + 1]) ** 2).mean().sqrt().item())
        fn = feat(v, D["u"][tr, s0 + h + 1])
        if kind == "lstm":
            o, state = net(fn[:, None], state)
            a = o[:, 0]
        else:
            win = torch.cat([win[:, 1:], fn[:, None]], 1)
    return np.array(err)


@torch.no_grad()
def wind_pinn(D, net):
    return net(D["WIN"])[..., 3:] * WS


def wind_observer(D, kd, alpha=0.2):
    """Classical disturbance observer: algebraic wind from IMU accel, then low-pass filter."""
    w_alg = D["vm"] + (D["am"] - GV_T - thrust_t(D["u"])) / kd
    est = torch.zeros_like(w_alg)
    est[:, 0] = w_alg[:, 0]
    for t in range(1, w_alg.shape[1]):
        est[:, t] = (1 - alpha) * est[:, t - 1] + alpha * w_alg[:, t]
    return est[:, K - 1:]


def rmse(a, b):
    return float(((a - b) ** 2).mean().sqrt())


# ---------------------------------------------------------------- experiment
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--iters", type=int, default=None)
    ap.add_argument("--seeds", type=int, default=None)
    args = ap.parse_args()
    os.makedirs("results", exist_ok=True)
    os.makedirs("figures", exist_ok=True)
    t0 = time.time()

    sizes = [1, 5, 20] if args.quick else [1, 2, 5, 10, 20]   # number of 30 s flights
    seeds = [0] if args.quick else [0, 1, 2]
    iters = 400 if args.quick else 1500
    n = 600                                                    # 30 s per flight
    iters = args.iters or iters
    seeds = list(range(args.seeds)) if args.seeds else seeds
    ntest = 4 if args.quick else 8

    train_pool = build(make_set(max(sizes), n, 1, 1.0))                 # mild wind
    test_mild = build(make_set(ntest, n, 100, 1.0))
    test_strong = build(make_set(ntest, n, 200, 3.0, gusts=True))       # unseen, strong + gusts
    calm = make_set(2, n, 300, 0.0)
    kd = fit_kd_calm(calm)
    print(f"system-ID drag from calm flight: kd = {kd:.3f}  (true {KD_TRUE})")

    tests = {"mild": test_mild, "strong": test_strong}
    R = {}                                                              # R[size][model] -> list of dicts

    def evaluate(kind, net):
        out = {}
        for name, T in tests.items():
            e = rollout(T, kind, net, kd)
            out[f"{name}_curve"] = e.tolist()
            out[f"{name}_avg"] = float(e.mean())
            if kind == "pinn":
                out[f"{name}_wind"] = rmse(wind_pinn(T, net), T["W"])
        return out

    for nt in sizes:
        D = subset(train_pool, nt)
        R[nt] = {m: [] for m in ["sysid", "mlp", "lstm", "pinn"]}
        R[nt]["sysid"].append(evaluate("sysid", None))
        for sd in seeds:
            for m in ["mlp", "lstm", "pinn"]:
                R[nt][m].append(evaluate(m, train(D, m, kd, iters, sd)))
        print(f"[{time.time() - t0:5.0f}s] {nt * 0.5:.1f} min  " + "  ".join(
            f"{m}={np.mean([r['strong_avg'] for r in R[nt][m]]):.3f}" for m in R[nt]))

    # ablation at a mid-size dataset
    nt_ab = sizes[len(sizes) // 2]
    D = subset(train_pool, nt_ab)
    abl = {}
    for name, kw in {"PINN (full)": {}, "no physics loss": {"lam_p": 0.0},
                     "no smoothness loss": {"lam_s": 0.0}}.items():
        runs = [evaluate("pinn", train(D, "pinn", kd, iters, sd, **kw)) for sd in seeds]
        abl[name] = {"strong_avg": float(np.mean([r["strong_avg"] for r in runs])),
                     "strong_wind": float(np.mean([r["strong_wind"] for r in runs]))}
        print("ablation", name, abl[name])

    # wind-estimation comparison on strong-wind test data (largest training set)
    Dmax = subset(train_pool, max(sizes))
    pinn = train(Dmax, "pinn", kd, iters, 0)
    w_pinn = wind_pinn(test_strong, pinn)
    w_obs = wind_observer(test_strong, kd)
    wind_cmp = {"PINN": rmse(w_pinn, test_strong["W"]), "Disturbance observer": rmse(w_obs, test_strong["W"]),
                "Zero-wind guess": rmse(torch.zeros_like(w_pinn), test_strong["W"])}
    print("wind RMSE (m/s) on strong-wind test:", wind_cmp)

    json.dump({"kd_sysid": kd, "sizes_min": [s * 0.5 for s in sizes], "R": {str(k): v for k, v in R.items()},
               "ablation": abl, "wind": wind_cmp}, open("results/results.json", "w"))

    # ------------------------------------------------------------ figures
    mins = [s * 0.5 for s in sizes]
    cols = {"sysid": "gray", "mlp": "tab:orange", "lstm": "tab:green", "pinn": "tab:blue"}
    lab = {"sysid": "System-ID", "mlp": "MLP", "lstm": "LSTM", "pinn": "PINN"}
    fig, ax = plt.subplots(1, 2, figsize=(11, 4))
    for a_, key, ttl in zip(ax, ["mild_avg", "strong_avg"], ["Mild wind (seen range)", "Strong wind + gusts (unseen)"]):
        for m in cols:
            mu = [np.mean([r[key] for r in R[s][m]]) for s in sizes]
            sd = [np.std([r[key] for r in R[s][m]]) for s in sizes]
            a_.errorbar(mins, mu, yerr=sd, marker="o", label=lab[m], color=cols[m], capsize=3)
        a_.set_xscale("log"); a_.set_yscale("log")
        a_.set_xlabel("Training data (minutes of flight)"); a_.set_ylabel("2 s rollout velocity RMSE (m/s)")
        a_.set_title(ttl); a_.grid(alpha=0.3)
    ax[0].legend()
    plt.tight_layout(); plt.savefig("figures/data_efficiency.png", dpi=150); plt.close()

    s_big = max(sizes)
    plt.figure(figsize=(5.5, 4))
    for m in cols:
        c = np.mean([r["strong_curve"] for r in R[s_big][m]], 0)
        plt.plot(np.arange(1, len(c) + 1) * DT, c, label=lab[m], color=cols[m])
    plt.xlabel("Rollout time (s)"); plt.ylabel("Velocity RMSE (m/s)"); plt.title("Error growth, strong wind")
    plt.legend(); plt.grid(alpha=0.3); plt.tight_layout(); plt.savefig("figures/rollout_error.png", dpi=150); plt.close()

    t = np.arange(K - 1, n) * DT
    fig, ax = plt.subplots(3, 1, figsize=(8, 6), sharex=True)
    for k, nm in enumerate("xyz"):
        ax[k].plot(t, test_strong["W"][0, :, k], "k", label="True wind")
        ax[k].plot(t, w_pinn[0, :, k], "tab:blue", label="PINN")
        ax[k].plot(t, w_obs[0, :, k], "tab:red", alpha=0.6, label="Observer")
        ax[k].set_ylabel(f"wind {nm} (m/s)")
    ax[0].legend(ncol=3); ax[2].set_xlabel("Time (s)")
    plt.tight_layout(); plt.savefig("figures/wind_estimate.png", dpi=150); plt.close()

    plt.figure(figsize=(6, 3.5))
    names = list(abl)
    plt.bar(names, [abl[k]["strong_wind"] for k in names], color="tab:blue")
    plt.ylabel("Wind RMSE (m/s)"); plt.title("Ablation: wind-estimation error (strong wind)")
    plt.tight_layout(); plt.savefig("figures/ablation.png", dpi=150); plt.close()

    # markdown table for the report / PPT
    with open("results/table.md", "w") as f:
        f.write(f"Rollout velocity RMSE (m/s), strong wind, {s_big * 0.5:.0f} min training data\n\n| Model | RMSE |\n|---|---|\n")
        for m in cols:
            f.write(f"| {lab[m]} | {np.mean([r['strong_avg'] for r in R[s_big][m]]):.3f} |\n")
        f.write("\nWind estimation RMSE (m/s)\n\n| Method | RMSE |\n|---|---|\n")
        for k, v in wind_cmp.items():
            f.write(f"| {k} | {v:.3f} |\n")
    print(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
