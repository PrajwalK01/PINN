# Git Commit Guide - Project Reorganization

## Stage 1: File Organization (Move to folders)

```bash
git add scripts/ docs/ tests/
git commit -m "refactor: Organize project into scripts/, docs/, and tests/ folders"
```

## Stage 2: Update paths in RUN.md

```bash
git add RUN.md
git commit -m "docs: Update RUN.md with new script paths"
```

## Stage 3: Add project structure documentation

```bash
git add PROJECT_STRUCTURE.md
git commit -m "docs: Add PROJECT_STRUCTURE.md with folder organization and validation workflow"
```

## Stage 4: Update README

```bash
git add README.md
git commit -m "docs: Update README with new project structure and quick start commands"
```

## Stage 5: Push all changes

```bash
git push origin main
```

---

## Summary of Changes

**Files moved:**
- ✅ 7 scripts → `scripts/`
- ✅ 3 tests → `tests/`
- ✅ 3 docs → `docs/`

**Files updated:**
- ✅ RUN.md (script paths)
- ✅ README.md (structure info)

**Files added:**
- ✅ PROJECT_STRUCTURE.md
- ✅ COMMIT_GUIDE.md

**Total commits:** 5 organized stages
