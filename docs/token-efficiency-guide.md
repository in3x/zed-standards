# Token Efficiency & Cost-Effective AI Workflows

A practical guide to eliminating token anxiety, maximizing developer velocity, and minimizing API bills across the Windows $\leftrightarrow$ WSL hybrid development environment.

---

## 1. The Core Architecture: The "Director & Actor" Split

Multi-turn coding agent conversations get expensive because context accumulates exponentially: 30 iterations of bash commands, tool invocations, and test outputs re-transmit hundreds of thousands of tokens on every turn.

To eliminate this cost, decouple architectural thinking from code execution:

```mermaid
graph LR
    A[Director: Windows Desktop<br>Flat-Rate Consumer AI Sub<br>Chat, Research & Docs] -->|Self-contained execution brief| B[Actor: WSL / Zed<br>Pay-Per-Token API Model<br>Edits, Tests & Commits]
    B -->|jj diff| C[Zero-Cost Audit<br>Paste diff to Director]
```

1. **The Director (Windows Desktop / Browser)**:
   - **Engine**: Flat-rate consumer subscription (e.g. Google Gemini AI Plus / Advanced).
   - **Cost**: **$0 incremental token cost** (covered by fixed monthly plan).
   - **Role**: Open-ended ideation, debating tradeoffs, exploring API documentation, drafting architectural runbooks, and polishing documentation prose.
   - **The Handoff**: Ask the Director for a self-contained execution brief:
     > *"We agreed on the design. Draft a self-contained execution prompt for a coding agent in `~/Projects/<repo>` with exact file paths, logic constraints, and test requirements."*

2. **The Actor (WSL / Zed Editor)**:
   - **Engine**: Low-cost, code-specialized API model (e.g. `codestral-latest`).
   - **Cost**: Pennies per session.
   - **Role**: Surgical file edits, running linters, executing unit tests over SSH, and running `ship it`.
   - **Why It Stays Cheap**: The agent starts fresh with a high-signal prompt instead of inheriting 50 turns of conversational exploration.

---

## 2. Inverting the Zed Default (Set and Forget)

The most common cause of high API bills is forgetting to switch models and accidentally leaving an expensive reasoning model active for routine tasks. 

**Flip the default failure mode from spending money to saving money:**

1. **Set a Low-Cost Default in Zed** (`Ctrl+,` $
ightarrow$ Open Settings):
   ```json
   {
     "assistant": {
       "default_model": {
         "provider": "mistral",
         "model": "codestral-latest"
       }
     }
   }
   ```
   *Result*: 90% of daily programming—surgical edits, formatting, test loops, and git/jj commits—runs on `codestral` automatically.

2. **Add a Rapid Model Switch Shortcut** (`Ctrl+K Ctrl+S` $
ightarrow$ Open Keymap):
   ```json
   [
     {
       "context": "Agent",
       "bindings": {
         "alt-m": "agent::ToggleModelMenu"
       }
     }
   }
   ```
   *Result*: Tapping `Alt+M` inside any agent thread pops the model menu immediately without touching the mouse.

---

## 3. The Windows $\leftrightarrow$ WSL Bridge

Because WSL2 runs as a first-class network filesystem, you can feed WSL context to your Windows Gemini desktop environment without copying files by hand.

### Access WSL Files Directly in Windows (`\\wsl.localhost\`)
Any Windows application can natively browse, read, and write WSL files:
```text
\\wsl.localhost\Ubuntu\home\eric\Projects\
```

1. Open Windows File Explorer (`Win + E`).
2. Navigate to `\\wsl.localhost\Ubuntu\home\eric\Projects`.
3. Right-click `Projects` $
ightarrow$ **"Pin to Quick Access"**.
4. When attaching files or directories in Gemini desktop/web, select your project straight from the Quick Access sidebar.

### Pipe Context from WSL to Windows Clipboard (`clip.exe`)
From any WSL terminal, pipe file contents or diffs directly to the Windows clipboard:
```bash
# Copy a file to Windows clipboard:
cat ~/.agents/skills/site-conf-pattern/SKILL.md | clip.exe

# Copy your active uncommitted diff:
jj --no-pager diff | clip.exe
```
Switch to Windows and press `Ctrl+V` in Gemini.

### Pop Windows Explorer from WSL
To quickly drag-and-drop a directory or file into Gemini:
```bash
explorer.exe .
```

---

## 4. The Zero-Cost Security & Quality Audit Pass

Never skip security audits to save money. Instead, route the audit through your flat-rate subscription:

1. Let `codestral` in Zed implement the feature and verify unit tests.
2. Generate the git diff in WSL:
   ```bash
   jj --no-pager diff | clip.exe
   ```
3. Paste the diff into your Windows Gemini chat:
   > *"Here is the diff implementing our feature. Perform an adversarial and defensive security audit: check for boundary leaks, injection traps, missing input validation, permissions, and race conditions."*
4. Apply any requested hardening fixes.

---

## 5. Summary Cheat Sheet

| Task | Where It Runs | Tool / Model | Cost Profile |
| :--- | :--- | :--- | :--- |
| **Brainstorming & Architecture** | Windows Desktop | Gemini (AI Plus sub) | $0 incremental |
| **Long-form Prose & Docs** | Windows Desktop | Gemini (AI Plus sub) | $0 incremental |
| **File Editing & Refactoring** | WSL (Zed) | `codestral-latest` | Fractions of a cent |
| **Plumbing (`ruff`, `jj push`)** | WSL (Zed) | `codestral-latest` | Fractions of a cent |
| **Deep Security Diff Audit** | Windows Desktop | Gemini (AI Plus sub) via `clip.exe` | $0 incremental |
| **One-Shot Complex Design** | WSL (Zed) | Gemini 3.8 Flash / Mistral Large | Pennies (fresh thread) |
