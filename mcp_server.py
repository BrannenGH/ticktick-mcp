#!/usr/bin/env python3
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer


BASE_DIR = Path(__file__).resolve().parent
SCRIPT = BASE_DIR / "scripts" / "ticktick.py"
DEFAULT_TIMEOUT_SECONDS = int(os.environ.get("MCP_SCRIPT_TIMEOUT_SECONDS", "90"))

mcp = MCPServer("ticktick")


def run_helper(args: list[str], timeout_seconds: int | None = None) -> Any:
    if not isinstance(args, list) or not all(isinstance(arg, str) for arg in args):
        return {"ok": False, "error": "args must be a list of strings"}

    timeout = timeout_seconds or DEFAULT_TIMEOUT_SECONDS
    try:
        completed = subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            cwd=str(BASE_DIR),
            text=True,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        return {
            "ok": False,
            "args": args,
            "error": f"Timed out after {timeout} seconds",
            "stdout": error.stdout,
            "stderr": error.stderr,
        }

    stdout = completed.stdout.strip()
    stderr = completed.stderr.strip()
    if completed.returncode != 0:
        return {
            "ok": False,
            "args": args,
            "returncode": completed.returncode,
            "stdout": stdout,
            "stderr": stderr,
        }

    if not stdout:
        return {"ok": True}

    try:
        return json.loads(stdout)
    except json.JSONDecodeError:
        return {"ok": True, "stdout": stdout, "stderr": stderr}


def add_optional(args: list[str], flag: str, value: Any) -> None:
    if value is not None:
        args.extend([flag, str(value)])


def add_optional_many(args: list[str], flag: str, values: list[Any] | None) -> None:
    if values is not None:
        for value in values:
            args.extend([flag, str(value)])


def add_task_fields(
    args: list[str],
    title: str | None,
    content: str | None,
    description: str | None,
    all_day: bool | None,
    start_date: str | None,
    due_date: str | None,
    time_zone: str | None,
    reminders: list[str] | None,
    tags: list[str] | None,
    repeat: str | None,
    priority: int | None,
    sort_order: int | None,
    items: list[dict] | None,
) -> None:
    add_optional(args, "--title", title)
    add_optional(args, "--content", content)
    add_optional(args, "--description", description)
    if all_day is True:
        args.append("--all-day")
    elif all_day is False:
        args.append("--no-all-day")
    add_optional(args, "--start-date", start_date)
    add_optional(args, "--due-date", due_date)
    add_optional(args, "--time-zone", time_zone)
    add_optional_many(args, "--reminder", reminders)
    add_optional_many(args, "--tag", tags)
    add_optional(args, "--repeat", repeat)
    add_optional(args, "--priority", priority)
    add_optional(args, "--sort-order", sort_order)
    if items is not None:
        args.extend(["--items", json.dumps(items)])


@mcp.tool()
def ticktick_authorization_url(
    scope: str = "tasks:read tasks:write",
    state: str | None = None,
    save_state: bool = True,
    timeout_seconds: int | None = None,
) -> Any:
    """Build a TickTick OAuth authorization URL for the user to visit."""
    args = ["authorization-url", "--scope", scope]
    add_optional(args, "--state", state)
    if not save_state:
        args.append("--no-save-state")
    return run_helper(args, timeout_seconds)


@mcp.tool()
def ticktick_exchange_token(
    oauth_response: str,
    scope: str = "tasks:read tasks:write",
    save: bool = False,
    allow_missing_state: bool = False,
    timeout_seconds: int | None = None,
) -> Any:
    """Exchange an OAuth authorization code (or full callback URL) for an access token.

    Set save=True to write the token to ticktick.env instead of returning it.
    """
    args = ["exchange-token", oauth_response, "--scope", scope]
    if save:
        args.append("--save")
    if allow_missing_state:
        args.append("--allow-missing-state")
    return run_helper(args, timeout_seconds)


@mcp.tool()
def ticktick_list_projects(timeout_seconds: int | None = None) -> Any:
    """List TickTick projects."""
    return run_helper(["projects"], timeout_seconds)


@mcp.tool()
def ticktick_get_project(project_id: str, timeout_seconds: int | None = None) -> Any:
    """Get one TickTick project by ID."""
    return run_helper(["project", project_id], timeout_seconds)


@mcp.tool()
def ticktick_get_project_data(project_id: str, timeout_seconds: int | None = None) -> Any:
    """Get a TickTick project along with its open tasks."""
    return run_helper(["project-data", project_id], timeout_seconds)


@mcp.tool()
def ticktick_create_project(
    name: str,
    color: str | None = None,
    sort_order: int | None = None,
    view_mode: str | None = None,
    kind: str | None = None,
    timeout_seconds: int | None = None,
) -> Any:
    """Create a TickTick project.

    view_mode choices: list, kanban, timeline. kind choices: TASK, NOTE.
    """
    args = ["create-project", "--name", name]
    add_optional(args, "--color", color)
    add_optional(args, "--sort-order", sort_order)
    add_optional(args, "--view-mode", view_mode)
    add_optional(args, "--kind", kind)
    return run_helper(args, timeout_seconds)


@mcp.tool()
def ticktick_update_project(
    project_id: str,
    name: str | None = None,
    color: str | None = None,
    sort_order: int | None = None,
    view_mode: str | None = None,
    kind: str | None = None,
    timeout_seconds: int | None = None,
) -> Any:
    """Update a TickTick project.

    view_mode choices: list, kanban, timeline. kind choices: TASK, NOTE.
    """
    args = ["update-project", project_id]
    add_optional(args, "--name", name)
    add_optional(args, "--color", color)
    add_optional(args, "--sort-order", sort_order)
    add_optional(args, "--view-mode", view_mode)
    add_optional(args, "--kind", kind)
    return run_helper(args, timeout_seconds)


@mcp.tool()
def ticktick_delete_project(project_id: str, timeout_seconds: int | None = None) -> Any:
    """Delete a TickTick project by ID."""
    return run_helper(["delete-project", project_id], timeout_seconds)


@mcp.tool()
def ticktick_get_task(
    project_id: str,
    task_id: str,
    timeout_seconds: int | None = None,
) -> Any:
    """Get one TickTick task by project and task ID."""
    return run_helper(["task", project_id, task_id], timeout_seconds)


@mcp.tool()
def ticktick_create_task(
    project_id: str,
    title: str,
    content: str | None = None,
    description: str | None = None,
    all_day: bool | None = None,
    start_date: str | None = None,
    due_date: str | None = None,
    time_zone: str | None = None,
    reminders: list[str] | None = None,
    tags: list[str] | None = None,
    repeat: str | None = None,
    priority: int | None = None,
    sort_order: int | None = None,
    items: list[dict] | None = None,
    timeout_seconds: int | None = None,
) -> Any:
    """Create a TickTick task.

    Dates use yyyy-MM-dd'T'HH:mm:ssZ. priority choices: 0, 1, 3, 5.
    items is a checklist as a list of TickTick subtask objects.
    """
    args = ["create-task", "--project-id", project_id, "--title", title]
    add_task_fields(
        args, None, content, description, all_day, start_date, due_date, time_zone,
        reminders, tags, repeat, priority, sort_order, items,
    )
    return run_helper(args, timeout_seconds)


@mcp.tool()
def ticktick_bulk_create_tasks(
    tasks: list[dict[str, Any]],
    timeout_seconds: int | None = None,
) -> Any:
    """Bulk-create TickTick tasks in one call.

    TickTick's API has no native batch-create endpoint, so this issues one
    create request per task and reports per-task success/failure; a failure
    on one task does not stop the others from being created.

    Each dict in `tasks` accepts the same keys as ticktick_create_task's
    arguments: project_id and title are required; content, description,
    all_day, start_date, due_date, time_zone, reminders, tags, repeat,
    priority, sort_order, and items are optional.
    """
    args = ["create-tasks", "--tasks", json.dumps(tasks)]
    return run_helper(args, timeout_seconds)


@mcp.tool()
def ticktick_update_task(
    task_id: str,
    project_id: str,
    title: str | None = None,
    content: str | None = None,
    description: str | None = None,
    all_day: bool | None = None,
    start_date: str | None = None,
    due_date: str | None = None,
    time_zone: str | None = None,
    reminders: list[str] | None = None,
    tags: list[str] | None = None,
    repeat: str | None = None,
    priority: int | None = None,
    sort_order: int | None = None,
    items: list[dict] | None = None,
    timeout_seconds: int | None = None,
) -> Any:
    """Update a TickTick task. project_id is required by the TickTick API even when unchanged."""
    args = ["update-task", task_id, "--project-id", project_id]
    add_task_fields(
        args, title, content, description, all_day, start_date, due_date, time_zone,
        reminders, tags, repeat, priority, sort_order, items,
    )
    return run_helper(args, timeout_seconds)


@mcp.tool()
def ticktick_bulk_update_tasks(
    tasks: list[dict[str, Any]],
    timeout_seconds: int | None = None,
) -> Any:
    """Bulk-update TickTick tasks in one call.

    Issues one update request per task and reports per-task success/failure;
    a failure on one task does not stop the others from being updated.

    Each dict in `tasks` requires task_id and project_id, plus any fields to
    change: title, content, description, all_day, start_date, due_date,
    time_zone, reminders, tags, repeat, priority, sort_order, items.
    """
    args = ["update-tasks", "--tasks", json.dumps(tasks)]
    return run_helper(args, timeout_seconds)


@mcp.tool()
def ticktick_complete_task(
    project_id: str,
    task_id: str,
    timeout_seconds: int | None = None,
) -> Any:
    """Mark a TickTick task complete."""
    return run_helper(["complete-task", project_id, task_id], timeout_seconds)


@mcp.tool()
def ticktick_bulk_complete_tasks(
    tasks: list[dict[str, str]],
    timeout_seconds: int | None = None,
) -> Any:
    """Bulk-complete TickTick tasks in one call.

    Issues one complete request per task and reports per-task success/failure;
    a failure on one task does not stop the others from being completed.

    Each dict in `tasks` requires project_id and task_id.
    """
    args = ["complete-tasks", "--tasks", json.dumps(tasks)]
    return run_helper(args, timeout_seconds)


@mcp.tool()
def ticktick_delete_task(
    project_id: str,
    task_id: str,
    timeout_seconds: int | None = None,
) -> Any:
    """Delete a TickTick task."""
    return run_helper(["delete-task", project_id, task_id], timeout_seconds)


@mcp.tool()
def ticktick_bulk_delete_tasks(
    tasks: list[dict[str, str]],
    timeout_seconds: int | None = None,
) -> Any:
    """Bulk-delete TickTick tasks in one call.

    Issues one delete request per task and reports per-task success/failure;
    a failure on one task does not stop the others from being deleted.

    Each dict in `tasks` requires project_id and task_id.
    """
    args = ["delete-tasks", "--tasks", json.dumps(tasks)]
    return run_helper(args, timeout_seconds)


@mcp.tool()
def ticktick_move_task(
    task_id: str,
    from_project_id: str,
    to_project_id: str,
    timeout_seconds: int | None = None,
) -> Any:
    """Move a TickTick task from one project to another."""
    return run_helper(
        ["move-task", task_id, "--from-project-id", from_project_id, "--to-project-id", to_project_id],
        timeout_seconds,
    )


@mcp.tool()
def ticktick_bulk_move_tasks(
    tasks: list[dict[str, str]],
    timeout_seconds: int | None = None,
) -> Any:
    """Bulk-move TickTick tasks between projects in one call.

    Unlike the other bulk task tools, TickTick's /task/move endpoint natively
    accepts a batch, so this sends every move in a single API request instead
    of one request per task.

    Each dict in `tasks` requires task_id, from_project_id, and to_project_id.
    """
    args = ["move-tasks", "--tasks", json.dumps(tasks)]
    return run_helper(args, timeout_seconds)


@mcp.tool()
def ticktick_list_tasks(
    project_ids: list[str] | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    priority: list[int] | None = None,
    tags: list[str] | None = None,
    status: list[int] | None = None,
    timeout_seconds: int | None = None,
) -> Any:
    """Filter open TickTick tasks. priority choices: 0, 1, 3, 5. status choices: 0 (normal), 2 (completed)."""
    args = ["tasks"]
    add_optional_many(args, "--project-id", project_ids)
    add_optional(args, "--start-date", start_date)
    add_optional(args, "--end-date", end_date)
    add_optional_many(args, "--priority", priority)
    add_optional_many(args, "--tag", tags)
    add_optional_many(args, "--status", status)
    return run_helper(args, timeout_seconds)


@mcp.tool()
def ticktick_list_completed_tasks(
    project_ids: list[str] | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    timeout_seconds: int | None = None,
) -> Any:
    """List completed TickTick tasks."""
    args = ["completed-tasks"]
    add_optional_many(args, "--project-id", project_ids)
    add_optional(args, "--start-date", start_date)
    add_optional(args, "--end-date", end_date)
    return run_helper(args, timeout_seconds)


if __name__ == "__main__":
    transport = os.environ.get("MCP_TRANSPORT", "streamable-http")
    if transport == "stdio":
        mcp.run(transport="stdio")
    else:
        mcp.run(
            transport=transport,
            host=os.environ.get("MCP_HOST", "0.0.0.0"),
            port=int(os.environ.get("MCP_PORT", "8000")),
        )
