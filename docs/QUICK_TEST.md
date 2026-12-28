# Quick Test - Verify Setup Works

## Test 1: Check Python on Ubuntu 24.04
```bash
wsl -d Ubuntu-24.04 bash -c "python3 --version"
```
**Expected:** Python 3.12.x

---

## Test 2: Check pymavlink installed
```bash
wsl -d Ubuntu-24.04 bash -c "python3 -m pip show pymavlink"
```
**Expected:** Version 2.4.50 or similar

---

## Test 3: Verify scripts exist
```bash
wsl -d Ubuntu-24.04 bash -c "ls -la '/mnt/c/Users/Prajwal K/OneDrive/Desktop/PINN_project_package/scripts/'"
```
**Expected:** Should see inject_wind.py and move_drone.py

---

## Test 4: Run inject_wind help
```bash
wsl -d Ubuntu-24.04 bash -c "cd '/mnt/c/Users/Prajwal K/OneDrive/Desktop/PINN_project_package' && python3 scripts/inject_wind.py --help"
```
**Expected:** Usage help message

---

## ⚠️ IMPORTANT: Commands for Presentation

**Always use `python3` on Ubuntu 24.04, NOT `python`**

### Correct ✅
```bash
python3 scripts/inject_wind.py --wind-n 5.0 --wind-e 2.0 --host 127.0.0.1
python3 scripts/move_drone.py --pattern circle --size 15 --altitude 3.0 --loop
```

### Wrong ❌
```bash
python scripts/inject_wind.py    # Will fail: command not found
```

---

## Optional: Create python alias (one-time setup)

If you want `python` to work, run this once:

```bash
wsl -d Ubuntu-24.04 bash -c "echo 'alias python=python3' >> ~/.bashrc"
wsl -d Ubuntu-24.04 bash -c "source ~/.bashrc"
```

After this, both `python` and `python3` will work.
