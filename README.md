# wt - Git Worktree CLI

Simple CLI tool for managing git worktrees with automation and quality-of-life features.

Inspired by https://github.com/johnlindquist/worktree-cli, but rewritten to Python (by Cursor), so the codebase is smaller and vibe-coding easier.

## Installation

```
git clone ...
export PATH=$PATH:/Users/strajk/Projects/Strajk~worktree-cli/bin
```

## Usage

```bash
wt new feature-branch    # Create new worktree
wt list                  # List all worktrees  
wt remove feature-branch # Remove worktree
wt merge feature-branch  # Merge and cleanup
```

## Features

• **Create worktrees** - `wt new <branch>` creates worktree at `../repo-branch`
• **List worktrees** - `wt list` shows all worktrees in clean format  
• **Remove worktrees** - `wt remove <branch>` with interactive selection
• **Merge & cleanup** - `wt merge <branch>` rebases, merges, and removes worktree
• **Purge all** - `wt purge` removes all non-main worktrees
• **Interactive prompts** - handles uncommitted changes, branch selection
• **Auto-copy .env** - copies environment files to new worktrees
• **Auto-install deps** - runs `ni` if package.json exists
• **Editor integration** - opens new worktrees in configured editor
• **Smart branching** - creates new branches or uses existing local/remote ones



