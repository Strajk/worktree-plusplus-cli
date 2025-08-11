#!/usr/bin/env python3
import os
import sys
import json
import subprocess
from pathlib import Path
import time
from typing import Optional, List, Tuple

import click
from rich.console import Console
from rich.prompt import Confirm, Prompt

console = Console()

# Get the original working directory from environment
ORIGINAL_CWD = os.environ.get('ORIGINAL_CWD', os.getcwd())

def run_git(*args) -> Tuple[int, str, str]:
    """Run git command and return (returncode, stdout, stderr)"""
    result = subprocess.run(['git'] + list(args), capture_output=True, text=True, cwd=ORIGINAL_CWD)
    return result.returncode, result.stdout.strip(), result.stderr.strip()

def run_git_in_dir(directory, *args) -> Tuple[int, str, str]:
    """Run git command in specific directory and return (returncode, stdout, stderr)"""
    result = subprocess.run(['git'] + list(args), capture_output=True, text=True, cwd=directory)
    return result.returncode, result.stdout.strip(), result.stderr.strip()

def get_current_branch() -> Optional[str]:
    """Get current branch name"""
    code, stdout, _ = run_git('rev-parse', '--abbrev-ref', 'HEAD')
    return stdout if code == 0 else None

def is_worktree_clean() -> bool:
    """Check if worktree is clean"""
    code, stdout, _ = run_git('status', '--porcelain')
    return code == 0 and not stdout

def is_worktree_clean_at_path(path) -> bool:
    """Check if worktree at specific path is clean"""
    code, stdout, _ = run_git_in_dir(path, 'status', '--porcelain')
    return code == 0 and not stdout

def is_main_repo_bare() -> bool:
    """Check if main repo is bare"""
    code, git_dir, _ = run_git('rev-parse', '--git-dir')
    if code != 0:
        return False
    
    code, bare_config, _ = run_git('config', '--get', '--bool', 'core.bare')
    return bare_config == 'true' if code == 0 else False

def handle_uncommitted_changes():
    """Handle uncommitted changes interactively. Returns 'continue', 'unstash', or False."""
    if is_worktree_clean():
        return 'continue'
    
    console.print("[yellow]Main worktree has uncommitted changes.[/yellow]")
    
    # Show detailed status
    code, status_output, _ = run_git('status', '--porcelain')
    if code == 0 and status_output:
        console.print("\n[cyan]Uncommitted changes:[/cyan]")
        for line in status_output.split('\n'):
            if line.strip():
                status = line[:2]
                filename = line[3:]
                if status.startswith('M'):
                    console.print(f"  [yellow]Modified:[/yellow] {filename}")
                elif status.startswith('A'):
                    console.print(f"  [green]Added:[/green] {filename}")
                elif status.startswith('D'):
                    console.print(f"  [red]Deleted:[/red] {filename}")
                elif status.startswith('R'):
                    console.print(f"  [blue]Renamed:[/blue] {filename}")
                elif status.startswith('C'):
                    console.print(f"  [magenta]Copied:[/magenta] {filename}")
                elif status.startswith('U'):
                    console.print(f"  [red]Unmerged:[/red] {filename}")
                elif status.startswith('??'):
                    console.print(f"  [cyan]Untracked:[/cyan] {filename}")
                else:
                    console.print(f"  {filename}")
        console.print()
    
    choices = [
        "1. Stash, create worktree, then unstash",
        "2. Stash changes and continue",
        "3. Commit changes and continue", 
        "4. Abort"
    ]
    
    console.print("How would you like to proceed?")
    for choice in choices:
        console.print(f"  [cyan]{choice}[/cyan]")
    
    while True:
        try:
            response = Prompt.ask("Enter your choice", choices=["1", "2", "3", "4"], default="4")
            
            if response == "1":
                # Stash changes and plan to unstash later
                console.print("[yellow]Stashing changes...[/yellow]")
                code, stdout, stderr = run_git('stash', 'push', '-m', 'Auto-stash before worktree creation (will unstash)')
                if code != 0:
                    console.print(f"[red]Failed to stash changes: {stderr}[/red]")
                    return False
                console.print("[green]Changes stashed successfully[/green]")
                return 'unstash'
                
            elif response == "2":
                # Stash changes
                console.print("[yellow]Stashing changes...[/yellow]")
                code, stdout, stderr = run_git('stash', 'push', '-m', 'Auto-stash before worktree creation')
                if code != 0:
                    console.print(f"[red]Failed to stash changes: {stderr}[/red]")
                    return False
                console.print("[green]Changes stashed successfully[/green]")
                return 'continue'
                
            elif response == "3":
                # Commit changes
                console.print("[yellow]Committing changes...[/yellow]")
                code, stdout, stderr = run_git('add', '-A')
                if code != 0:
                    console.print(f"[red]Failed to stage changes: {stderr}[/red]")
                    return False
                
                commit_message = Prompt.ask("Enter commit message", default="Auto-commit before worktree creation")
                code, stdout, stderr = run_git('commit', '-m', commit_message)
                if code != 0:
                    console.print(f"[red]Failed to commit changes: {stderr}[/red]")
                    return False
                console.print("[green]Changes committed successfully[/green]")
                return 'continue'
                
            elif response == "4":
                # Abort
                console.print("[yellow]Operation aborted[/yellow]")
                return False
                
        except (KeyboardInterrupt, EOFError):
            console.print("\n[yellow]Operation aborted[/yellow]")
            return False

def get_config_path() -> Path:
    """Get config file path"""
    config_dir = Path.home() / '.config' / 'wt'
    config_dir.mkdir(parents=True, exist_ok=True)
    return config_dir / 'config.json'

def load_config() -> dict:
    """Load configuration"""
    config_path = get_config_path()
    if config_path.exists():
        return json.loads(config_path.read_text())
    return {'editor': 'cursor'}

def save_config(config: dict):
    """Save configuration"""
    get_config_path().write_text(json.dumps(config, indent=2))

def get_available_branches_with_worktrees() -> Tuple[List[str], dict]:
    """Get list of branches with worktrees and their paths. Returns (branches, worktree_map)"""
    code, worktrees, _ = run_git('worktree', 'list', '--porcelain')
    if code != 0:
        console.print("[red]Failed to list worktrees[/red]")
        sys.exit(1)
    
    branches = []
    worktree_map = {}
    current_path = None
    current_branch = None
    repo_name = Path(ORIGINAL_CWD).name
    
    lines = worktrees.split('\n')
    for line in lines:
        if line.startswith('worktree '):
            # New worktree entry - process previous one if exists
            if current_path and current_path != ORIGINAL_CWD:
                # Extract the distinguishing part of the path (same logic as list command)
                path_obj = Path(current_path)
                worktree_name = path_obj.name
                
                # Skip the main worktree (same logic as list command)
                if worktree_name != repo_name:
                    # Remove the repo prefix if present (same logic as list command)
                    if worktree_name.startswith(f"{repo_name}-"):
                        display_name = worktree_name[len(repo_name)+1:]
                    else:
                        display_name = worktree_name
                    
                    branches.append(display_name)
                    worktree_map[display_name] = current_path
            
            # Start new worktree entry
            current_path = line.split(' ', 1)[1]
            current_branch = None
            
        elif line.startswith('branch ') and current_path:
            # Extract branch name from refs/heads/branch-name format
            branch_ref = line.split(' ', 1)[1]
            current_branch = branch_ref.split('/')[-1] if '/' in branch_ref else branch_ref
    
    # Process the last worktree entry
    if current_path and current_path != ORIGINAL_CWD:
        path_obj = Path(current_path)
        worktree_name = path_obj.name
        
        if worktree_name != repo_name:
            if worktree_name.startswith(f"{repo_name}-"):
                display_name = worktree_name[len(repo_name)+1:]
            else:
                display_name = worktree_name
            
            branches.append(display_name)
            worktree_map[display_name] = current_path
    
    return branches, worktree_map

def select_branch_interactively(branches: List[str], action: str = "select") -> Optional[str]:
    """Select a branch interactively from a list. Returns selected branch or None if cancelled."""
    if not branches:
        console.print(f"[yellow]No worktrees available to {action}[/yellow]")
        return None
    
    console.print(f"[cyan]Select branch to {action}:[/cyan]")
    for i, branch in enumerate(branches, 1):
        console.print(f"  {i}. {branch}")
    
    while True:
        try:
            choice = click.prompt('Enter number', type=int)
            if 1 <= choice <= len(branches):
                return branches[choice - 1]
            console.print("[red]Invalid choice[/red]")
        except (ValueError, EOFError, KeyboardInterrupt):
            return None

@click.group()
def cli():
    """Manage git worktrees"""
    pass

@cli.command()
@click.argument('branch_name', required=False)
def new(branch_name):
    # Removed due to adding "HEAD" to the command
    # stash_action = handle_uncommitted_changes()
    # if stash_action == False:
    #     sys.exit(1)
    
    if not branch_name:
        branch_name = click.prompt('Branch name')
    
    # Check if branch exists
    code, branches, _ = run_git('branch', '-r')
    remote_exists = f'origin/{branch_name}' in branches
    
    code, branches, _ = run_git('branch')
    local_exists = branch_name in branches
    
    
    # Determine worktree path
    repo_name = Path(ORIGINAL_CWD).name
    path = f"../{repo_name}-{branch_name}"
    
    # Create worktree
    cmd = ['worktree', 'add', path, 'HEAD']
    
    if local_exists or remote_exists:
        # Branch exists, use existing branch
        cmd.append(branch_name)
    else:
        # Branch doesn't exist, create new branch
        cmd.extend(['-b', branch_name])
    
    code, stdout, stderr = run_git(*cmd)
    if code != 0:
        console.print(f"[red]Failed to create worktree: {stderr}[/red]")
        sys.exit(1)
    
    console.print(f"[green]Created worktree at {path}[/green]")
    
    abs_path_new = Path(ORIGINAL_CWD) / path
    editor = load_config()['editor']
    console.print(f"Opening in {editor}, path: {abs_path_new}")
    subprocess.run([editor, abs_path_new])
    if editor == 'cursor':
        # use clai to send commands to the cursor instance
        # create ~/clai/vscode-ext/<workspace>-req.json
        # send commands to the cursor instance:
        # create terminal, open scm, close composer
        req_path = Path.home() / 'clai' / 'vscode-ext' / f'{repo_name}-{branch_name}-req.json'
        req_path.write_text(json.dumps({
            "commands": [
                {
                    "commandId": "workbench.action.createTerminalEditor",
                    "uuid": "command-1-123",
                    "args": [],
                }, {
                    "commandId": "workbench.view.scm",
                    "uuid": "command-2-123",
                    "args": [],
                }, {
                    "commandId": "workbench.action.backgroundComposer.close",
                    "uuid": "command-3-123",
                    "args": [],
                }
            ]
        }))
        

    # Copy .env if exists from old to new
    env_path = Path(ORIGINAL_CWD) / '.env'
    if env_path.exists():
        console.print("Copying .env file...")
        env_path_new = Path(ORIGINAL_CWD) / path / '.env'
        subprocess.run(['cp', str(env_path), str(env_path_new)])

    # Install dependencies if package.json exists
    package_json_path = Path(ORIGINAL_CWD) / 'package.json'
    if package_json_path.exists():
        console.print("Installing dependencies with ni...")
        subprocess.run(['ni'], cwd=abs_path_new)
    


@cli.command(name='list')
def list_worktrees():
    """List all worktrees"""
    code, stdout, stderr = run_git('worktree', 'list')
    if code != 0:
        console.print(f"[red]Failed to list worktrees: {stderr}[/red]")
        sys.exit(1)
    
    # Parse and format the output
    lines = stdout.strip().split('\n')
    repo_name = Path(ORIGINAL_CWD).name
    
    for line in lines:
        if not line.strip():
            continue
            
        parts = line.split()
        if len(parts) >= 2:
            path = parts[0]
            commit = parts[1]
            
            # Extract the distinguishing part of the path
            path_obj = Path(path)
            worktree_name = path_obj.name
            
            # Skip the main worktree (shows full path)
            if worktree_name == repo_name:
                continue
                
            # Remove the repo prefix if present (e.g., "lynx-mvp-loader" -> "loader")
            if worktree_name.startswith(f"{repo_name}-"):
                display_name = worktree_name[len(repo_name)+1:]
            else:
                display_name = worktree_name
                
            console.print(f"{display_name:<15} {commit}")
        else:
            # Fallback to original line if parsing fails
            console.print(line)

@cli.command()
@click.argument('path_or_branch', required=False)
@click.option('-f', '--force', is_flag=True, help='Force removal')
def remove(path_or_branch, force):
    """Remove a worktree"""
    if is_main_repo_bare():
        console.print("[red]Error: Cannot run this command from a bare repository[/red]")
        sys.exit(1)
    
    # If no branch/path provided, select interactively
    if not path_or_branch:
        branches, worktree_map = get_available_branches_with_worktrees()
        selected_branch = select_branch_interactively(branches, "remove")
        if not selected_branch:
            sys.exit(1)
        path_or_branch = selected_branch
    
    # Check if it's a direct path first
    if os.path.exists(path_or_branch):
        worktree_path = path_or_branch
    else:
        # Find worktree by branch name
        branches, worktree_map = get_available_branches_with_worktrees()
        
        # Direct match first
        if path_or_branch in worktree_map:
            worktree_path = worktree_map[path_or_branch]
        else:
            # Try to find by partial match (e.g., "loader" matching "project-loader")
            worktree_path = None
            for branch, path in worktree_map.items():
                if path.endswith(f'-{path_or_branch}'):
                    worktree_path = path
                    break
        
        if not worktree_path:
            console.print(f"[red]No worktree found for '{path_or_branch}'. Use 'wt list' to see available worktrees.[/red]")
            sys.exit(1)
    
    cmd = ['worktree', 'remove', worktree_path]
    if force:
        cmd.append('--force')
    
    code, stdout, stderr = run_git(*cmd)
    if code != 0:
        console.print(f"[red]Failed to remove worktree: {stderr}[/red]")
        sys.exit(1)
    
    console.print(f"[green]Removed worktree {worktree_path}[/green]")

@cli.command()
@click.argument('branch_name', required=False)
@click.option('-f', '--force', is_flag=True, help='Force removal after merge')
def merge(branch_name, force):
    """Merge and remove worktree"""
    if is_main_repo_bare():
        console.print("[red]Error: Cannot run this command from a bare repository[/red]")
        sys.exit(1)
    
    # Get list of worktrees with branches
    branches, worktree_map = get_available_branches_with_worktrees()
    
    # Select branch interactively if not provided
    if not branch_name:
        branch_name = select_branch_interactively(branches, "merge")
        if not branch_name:
            sys.exit(1)
    
    # Find worktree path
    worktree_path = worktree_map.get(branch_name)
    if not worktree_path:
        console.print(f"[red]No worktree found for branch {branch_name}[/red]")
        sys.exit(1)
    
    # Check for uncommitted changes
    if not is_worktree_clean_at_path(worktree_path):
        console.print(f"[yellow]Committing changes in {worktree_path}...[/yellow]")
        run_git_in_dir(worktree_path, 'add', '-A')
        run_git_in_dir(worktree_path, 'commit', '-m', f'Auto-commit before rebase from {branch_name}')
    
    # Rebase the feature branch onto current branch
    current = get_current_branch()
    console.print(f"[yellow]Rebasing {branch_name} onto {current}...[/yellow]")
    
    # Switch to the feature branch in its worktree and rebase
    code, stdout, stderr = run_git_in_dir(worktree_path, 'rebase', current)
    if code != 0:
        console.print(f"[red]Rebase failed: {stderr}[/red]")
        console.print("[yellow]You may need to resolve conflicts manually.[/yellow]")
        sys.exit(1)
    
    # Fast-forward merge the rebased branch
    console.print(f"[yellow]Fast-forward merging {branch_name} into {current}...[/yellow]")
    code, stdout, stderr = run_git('merge', '--ff-only', branch_name)
    if code != 0:
        console.print(f"[red]Fast-forward merge failed: {stderr}[/red]")
        sys.exit(1)
    
    console.print("[green]Rebase and merge successful[/green]")
    
    # Remove worktree
    cmd = ['worktree', 'remove', worktree_path]
    if force:
        cmd.append('--force')
    run_git(*cmd)
    console.print(f"[green]Removed worktree {worktree_path}[/green]")

@cli.command()
def purge():
    """Remove all worktrees except main"""
    branches, worktree_map = get_available_branches_with_worktrees()
    
    # Filter to only include non-main branches
    to_remove = []
    for branch, path in worktree_map.items():
        if branch not in ['main', 'master']:
            to_remove.append((path, branch))
    
    if not to_remove:
        console.print("[yellow]No worktrees to remove[/yellow]")
        return
    
    console.print("Will remove:")
    for path, branch in to_remove:
        console.print(f"  {path} ({branch})")
    
    if not Confirm.ask("Continue?"):
        return
    
    for path, branch in to_remove:
        if Confirm.ask(f"Remove {path} ({branch})?"):
            code, _, stderr = run_git('worktree', 'remove', path, '--force')
            if code != 0:
                console.print(f"[red]Failed to remove {path}: {stderr}[/red]")
            else:
                console.print(f"[green]Removed {path}[/green]")

@cli.group()
def config():
    """Manage configuration"""
    pass

@config.group()
def set():
    """Set configuration values"""
    pass

@set.command()
@click.argument('editor_name')
def editor(editor_name):
    """Set default editor"""
    cfg = load_config()
    cfg['editor'] = editor_name
    save_config(cfg)
    console.print(f"[green]Default editor set to '{editor_name}'[/green]")

@config.group()
def get():
    """Get configuration values"""
    pass

@get.command()
def editor():
    """Get default editor"""
    console.print(load_config()['editor'])

@config.command()
def path():
    """Show config file path"""
    console.print(str(get_config_path()))

if __name__ == '__main__':
    cli()