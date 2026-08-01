#!/usr/bin/env python3
import argparse
import base64
import json
import os
import secrets
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parent.parent / "ticktick.env"
OAUTH_STATE_FILE = Path(__file__).resolve().parent.parent / ".ticktick-oauth-state"
DEFAULT_API_URL = "https://api.ticktick.com/open/v1"
DEFAULT_OAUTH_URL = "https://ticktick.com/oauth"


def load_env():
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


def open_json(request, raise_on_error=True):
    try:
        with urllib.request.urlopen(request) as response:
            body = response.read().decode("utf-8")
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8")
        try:
            details = json.loads(body)
        except json.JSONDecodeError:
            details = body or error.reason
        if not raise_on_error:
            return {"ok": False, "status": error.code, "error": details}
        print(json.dumps({"status": error.code, "error": details}, indent=2), file=sys.stderr)
        raise SystemExit(1) from error
    except urllib.error.URLError as error:
        if not raise_on_error:
            return {"ok": False, "error": f"TickTick request failed: {error.reason}"}
        raise SystemExit(f"TickTick request failed: {error.reason}") from error


def request_json(path, method="GET", payload=None, raise_on_error=True):
    load_env()
    token = os.environ.get("TICKTICK_ACCESS_TOKEN")
    if not token:
        raise SystemExit(f"Set TICKTICK_ACCESS_TOKEN in {ENV_FILE}.")
    base_url = os.environ.get("TICKTICK_API_URL", DEFAULT_API_URL).rstrip("/")
    data = None
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(
        f"{base_url}{path}", data=data, method=method, headers=headers
    )
    return open_json(request, raise_on_error=raise_on_error)


def required_env(name):
    load_env()
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"Set {name} in {ENV_FILE}.")
    return value


def authorization_url(args):
    load_env()
    oauth_url = os.environ.get("TICKTICK_OAUTH_URL", DEFAULT_OAUTH_URL).rstrip("/")
    params = {
        "client_id": required_env("TICKTICK_CLIENT_ID"),
        "scope": args.scope,
        "state": args.state or secrets.token_urlsafe(24),
        "redirect_uri": required_env("TICKTICK_REDIRECT_URI"),
        "response_type": "code",
    }
    if args.save_state:
        OAUTH_STATE_FILE.write_text(params["state"] + "\n")
        OAUTH_STATE_FILE.chmod(0o600)
    return {
        "authorization_url": f"{oauth_url}/authorize?{urllib.parse.urlencode(params)}",
        "state": params["state"],
        "state_saved": args.save_state,
    }


def parse_oauth_response(value):
    if "://" not in value:
        return value, None
    params = urllib.parse.parse_qs(urllib.parse.urlparse(value).query)
    if params.get("error"):
        description = params.get("error_description", params["error"])[0]
        raise SystemExit(f"TickTick authorization failed: {description}")
    if not params.get("code"):
        raise SystemExit("The callback URL does not contain an authorization code.")
    return params["code"][0], params.get("state", [None])[0]


def save_env_value(name, value):
    lines = ENV_FILE.read_text().splitlines() if ENV_FILE.exists() else []
    prefix = f"{name}="
    replacement = f"{prefix}{value}"
    for index, line in enumerate(lines):
        if line.startswith(prefix):
            lines[index] = replacement
            break
    else:
        lines.append(replacement)
    ENV_FILE.write_text("\n".join(lines) + "\n")
    ENV_FILE.chmod(0o600)


def exchange_token(args):
    load_env()
    client_id = required_env("TICKTICK_CLIENT_ID")
    client_secret = required_env("TICKTICK_CLIENT_SECRET")
    oauth_url = os.environ.get("TICKTICK_OAUTH_URL", DEFAULT_OAUTH_URL).rstrip("/")
    basic = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
    code, returned_state = parse_oauth_response(args.oauth_response)
    if OAUTH_STATE_FILE.exists():
        expected_state = OAUTH_STATE_FILE.read_text().strip()
        if returned_state is None:
            if not args.allow_missing_state:
                raise SystemExit(
                    "Pass the full callback URL so the saved OAuth state can be verified, "
                    "or use --allow-missing-state with a bare code."
                )
        elif not secrets.compare_digest(returned_state, expected_state):
            raise SystemExit("OAuth state mismatch; start a new authorization flow.")
    data = urllib.parse.urlencode(
        {
            "code": code,
            "grant_type": "authorization_code",
            "scope": args.scope,
            "redirect_uri": required_env("TICKTICK_REDIRECT_URI"),
        }
    ).encode()
    request = urllib.request.Request(
        f"{oauth_url}/token",
        data=data,
        method="POST",
        headers={
            "Authorization": f"Basic {basic}",
            "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )
    result = open_json(request)
    if args.save:
        token = result.get("access_token")
        if not token:
            raise SystemExit("TickTick token response did not contain an access token.")
        save_env_value("TICKTICK_ACCESS_TOKEN", token)
        OAUTH_STATE_FILE.unlink(missing_ok=True)
        return {"saved": True, "token_type": result.get("token_type"), "scope": result.get("scope")}
    return result


def json_value(value):
    try:
        return json.loads(value)
    except json.JSONDecodeError as error:
        raise argparse.ArgumentTypeError(f"invalid JSON: {error.msg}") from error


def add_task_fields(parser, required=False):
    parser.add_argument("--project-id", required=required)
    parser.add_argument("--title", required=required)
    parser.add_argument("--content")
    parser.add_argument("--description")
    parser.add_argument("--all-day", action=argparse.BooleanOptionalAction, default=None)
    parser.add_argument("--start-date", help="yyyy-MM-dd'T'HH:mm:ssZ")
    parser.add_argument("--due-date", help="yyyy-MM-dd'T'HH:mm:ssZ")
    parser.add_argument("--time-zone", help="IANA time zone, such as America/Chicago")
    parser.add_argument("--reminder", action="append")
    parser.add_argument("--tag", action="append")
    parser.add_argument("--repeat", help="Recurring rule including the RRULE: prefix")
    parser.add_argument("--priority", type=int, choices=(0, 1, 3, 5))
    parser.add_argument("--sort-order", type=int)
    parser.add_argument("--items", type=json_value, help="Checklist items as a JSON array")


def task_payload(args, creating=False):
    fields = {
        "project_id": "projectId",
        "title": "title",
        "content": "content",
        "description": "desc",
        "all_day": "isAllDay",
        "start_date": "startDate",
        "due_date": "dueDate",
        "time_zone": "timeZone",
        "repeat": "repeatFlag",
        "priority": "priority",
        "sort_order": "sortOrder",
        "items": "items",
    }
    payload = {
        target: getattr(args, source)
        for source, target in fields.items()
        if getattr(args, source, None) is not None
    }
    if args.reminder is not None:
        payload["reminders"] = args.reminder
    if args.tag is not None:
        payload["tags"] = args.tag
    if creating:
        missing = [key for key in ("title", "projectId") if key not in payload]
        if missing:
            raise SystemExit(f"Missing required fields: {', '.join(missing)}")
    else:
        payload["id"] = args.task_id
        if "projectId" not in payload:
            raise SystemExit("Updating a task requires --project-id.")
        if len(payload) == 2:
            raise SystemExit("No update fields provided.")
    return payload


def build_task_payload(data, creating=True):
    """Build a create/update-task payload from a plain dict (used for bulk operations)."""
    fields = {
        "project_id": "projectId",
        "title": "title",
        "content": "content",
        "description": "desc",
        "all_day": "isAllDay",
        "start_date": "startDate",
        "due_date": "dueDate",
        "time_zone": "timeZone",
        "repeat": "repeatFlag",
        "priority": "priority",
        "sort_order": "sortOrder",
        "items": "items",
        "reminders": "reminders",
        "tags": "tags",
    }
    payload = {
        target: data[source]
        for source, target in fields.items()
        if data.get(source) is not None
    }
    if creating:
        missing = [key for key in ("title", "projectId") if key not in payload]
        if missing:
            raise ValueError(f"Missing required fields: {', '.join(missing)}")
        return payload

    task_id = data.get("task_id")
    if not task_id:
        raise ValueError("Missing required field: task_id")
    payload["id"] = task_id
    if "projectId" not in payload:
        raise ValueError("Missing required field: project_id")
    if len(payload) == 2:
        raise ValueError("No update fields provided.")
    return payload


def run_bulk(items, count_label, handler):
    """Run handler(item) over a JSON array of dicts, isolating per-item failures."""
    if not isinstance(items, list) or not items:
        raise SystemExit("--tasks must be a non-empty JSON array of objects.")
    results = []
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            results.append({"index": index, "ok": False, "error": "Each item must be a JSON object."})
            continue
        try:
            response = handler(item)
        except ValueError as error:
            results.append({"index": index, "ok": False, "error": str(error)})
            continue
        if isinstance(response, dict) and response.get("ok") is False:
            results.append({"index": index, "ok": False, "error": response.get("error"), "status": response.get("status")})
        else:
            results.append({"index": index, "ok": True, "task": response})
    return {
        count_label: sum(1 for r in results if r["ok"]),
        "failed": sum(1 for r in results if not r["ok"]),
        "results": results,
    }


def move_tasks_payload(items):
    if not isinstance(items, list) or not items:
        raise SystemExit("--tasks must be a non-empty JSON array of objects.")
    payload = []
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            raise SystemExit(f"Item {index}: each item must be a JSON object.")
        task_id = item.get("task_id")
        from_project_id = item.get("from_project_id")
        to_project_id = item.get("to_project_id")
        missing = [
            name for name, value in (
                ("task_id", task_id),
                ("from_project_id", from_project_id),
                ("to_project_id", to_project_id),
            ) if not value
        ]
        if missing:
            raise SystemExit(f"Item {index}: missing required fields: {', '.join(missing)}")
        payload.append({"taskId": task_id, "fromProjectId": from_project_id, "toProjectId": to_project_id})
    return payload


def add_project_fields(parser, required=False):
    parser.add_argument("--name", required=required)
    parser.add_argument("--color")
    parser.add_argument("--sort-order", type=int)
    parser.add_argument("--view-mode", choices=("list", "kanban", "timeline"))
    parser.add_argument("--kind", choices=("TASK", "NOTE"))


def project_payload(args):
    fields = {
        "name": "name",
        "color": "color",
        "sort_order": "sortOrder",
        "view_mode": "viewMode",
        "kind": "kind",
    }
    payload = {
        target: getattr(args, source)
        for source, target in fields.items()
        if getattr(args, source, None) is not None
    }
    if not payload:
        raise SystemExit("No project fields provided.")
    return payload


def filter_payload(args, completed=False):
    payload = {}
    for source, target in (
        ("project_id", "projectIds"),
        ("start_date", "startDate"),
        ("end_date", "endDate"),
    ):
        value = getattr(args, source, None)
        if value:
            payload[target] = value
    if not completed:
        for source, target in (("priority", "priority"), ("tag", "tag"), ("status", "status")):
            value = getattr(args, source, None)
            if value:
                payload[target] = value
    return payload


def main():
    parser = argparse.ArgumentParser(description="Small TickTick Open API helper.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    auth = sub.add_parser("authorization-url", help="Build an OAuth authorization URL.")
    auth.add_argument("--scope", default="tasks:read tasks:write")
    auth.add_argument("--state", help="Generated when omitted")
    auth.add_argument(
        "--no-save-state", dest="save_state", action="store_false",
        help="Do not save OAuth state for verification during token exchange.",
    )
    token = sub.add_parser("exchange-token", help="Exchange an OAuth code for a token.")
    token.add_argument("oauth_response", help="Authorization code or full callback URL")
    token.add_argument("--scope", default="tasks:read tasks:write")
    token.add_argument("--save", action="store_true", help="Save the access token to ticktick.env without printing it.")
    token.add_argument(
        "--allow-missing-state", action="store_true",
        help="Allow a bare code when a saved OAuth state exists.",
    )

    sub.add_parser("projects", help="List projects.")
    project = sub.add_parser("project", help="Get one project.")
    project.add_argument("project_id")
    project_data = sub.add_parser("project-data", help="Get a project and open tasks.")
    project_data.add_argument("project_id")
    create_project = sub.add_parser("create-project", help="Create a project.")
    add_project_fields(create_project, required=True)
    update_project = sub.add_parser("update-project", help="Update a project.")
    update_project.add_argument("project_id")
    add_project_fields(update_project)
    delete_project = sub.add_parser("delete-project", help="Delete a project.")
    delete_project.add_argument("project_id")

    task = sub.add_parser("task", help="Get one task.")
    task.add_argument("project_id")
    task.add_argument("task_id")
    create_task = sub.add_parser("create-task", help="Create a task.")
    add_task_fields(create_task, required=True)
    create_tasks = sub.add_parser("create-tasks", help="Bulk-create tasks.")
    create_tasks.add_argument(
        "--tasks", required=True, type=json_value,
        help="JSON array of task objects (same fields as create-task: project_id, "
        "title, content, description, all_day, start_date, due_date, time_zone, "
        "reminders, tags, repeat, priority, sort_order, items).",
    )
    update_task = sub.add_parser("update-task", help="Update a task.")
    update_task.add_argument("task_id")
    add_task_fields(update_task)
    update_tasks = sub.add_parser("update-tasks", help="Bulk-update tasks.")
    update_tasks.add_argument(
        "--tasks", required=True, type=json_value,
        help="JSON array of task objects. Each requires task_id and project_id, plus "
        "any fields to change: title, content, description, all_day, start_date, "
        "due_date, time_zone, reminders, tags, repeat, priority, sort_order, items.",
    )
    for command, help_text in (("complete-task", "Complete a task."), ("delete-task", "Delete a task.")):
        command_parser = sub.add_parser(command, help=help_text)
        command_parser.add_argument("project_id")
        command_parser.add_argument("task_id")
    delete_tasks = sub.add_parser("delete-tasks", help="Bulk-delete tasks.")
    delete_tasks.add_argument(
        "--tasks", required=True, type=json_value,
        help="JSON array of objects, each with project_id and task_id.",
    )
    move = sub.add_parser("move-task", help="Move a task between projects.")
    move.add_argument("task_id")
    move.add_argument("--from-project-id", required=True)
    move.add_argument("--to-project-id", required=True)
    move_tasks = sub.add_parser("move-tasks", help="Bulk-move tasks between projects.")
    move_tasks.add_argument(
        "--tasks", required=True, type=json_value,
        help="JSON array of objects, each with task_id, from_project_id, and to_project_id.",
    )
    complete_tasks = sub.add_parser("complete-tasks", help="Bulk-complete tasks.")
    complete_tasks.add_argument(
        "--tasks", required=True, type=json_value,
        help="JSON array of objects, each with project_id and task_id.",
    )

    tasks = sub.add_parser("tasks", help="Filter tasks.")
    tasks.add_argument("--project-id", action="append")
    tasks.add_argument("--start-date")
    tasks.add_argument("--end-date")
    tasks.add_argument("--priority", action="append", type=int, choices=(0, 1, 3, 5))
    tasks.add_argument("--tag", action="append")
    tasks.add_argument("--status", action="append", type=int, choices=(0, 2))
    completed = sub.add_parser("completed-tasks", help="List completed tasks.")
    completed.add_argument("--project-id", action="append")
    completed.add_argument("--start-date")
    completed.add_argument("--end-date")

    args = parser.parse_args()
    if args.cmd == "authorization-url":
        result = authorization_url(args)
    elif args.cmd == "exchange-token":
        result = exchange_token(args)
    elif args.cmd == "projects":
        result = request_json("/project")
    elif args.cmd == "project":
        result = request_json(f"/project/{args.project_id}")
    elif args.cmd == "project-data":
        result = request_json(f"/project/{args.project_id}/data")
    elif args.cmd == "create-project":
        result = request_json("/project", "POST", project_payload(args))
    elif args.cmd == "update-project":
        result = request_json(f"/project/{args.project_id}", "POST", project_payload(args))
    elif args.cmd == "delete-project":
        result = request_json(f"/project/{args.project_id}", "DELETE")
    elif args.cmd == "task":
        result = request_json(f"/project/{args.project_id}/task/{args.task_id}")
    elif args.cmd == "create-task":
        result = request_json("/task", "POST", task_payload(args, True))
    elif args.cmd == "create-tasks":
        result = run_bulk(
            args.tasks, "created",
            lambda item: request_json(
                "/task", "POST", build_task_payload(item, creating=True), raise_on_error=False
            ),
        )
    elif args.cmd == "update-task":
        result = request_json(f"/task/{args.task_id}", "POST", task_payload(args))
    elif args.cmd == "update-tasks":
        def update_one(item):
            payload = build_task_payload(item, creating=False)
            return request_json(f"/task/{payload['id']}", "POST", payload, raise_on_error=False)
        result = run_bulk(args.tasks, "updated", update_one)
    elif args.cmd == "complete-task":
        result = request_json(f"/project/{args.project_id}/task/{args.task_id}/complete", "POST")
    elif args.cmd == "complete-tasks":
        def complete_one(item):
            project_id = item.get("project_id")
            task_id = item.get("task_id")
            if not project_id or not task_id:
                raise ValueError("Missing required fields: project_id, task_id")
            return request_json(f"/project/{project_id}/task/{task_id}/complete", "POST", raise_on_error=False)
        result = run_bulk(args.tasks, "completed", complete_one)
    elif args.cmd == "delete-task":
        result = request_json(f"/project/{args.project_id}/task/{args.task_id}", "DELETE")
    elif args.cmd == "delete-tasks":
        def delete_one(item):
            project_id = item.get("project_id")
            task_id = item.get("task_id")
            if not project_id or not task_id:
                raise ValueError("Missing required fields: project_id, task_id")
            return request_json(f"/project/{project_id}/task/{task_id}", "DELETE", raise_on_error=False)
        result = run_bulk(args.tasks, "deleted", delete_one)
    elif args.cmd == "move-task":
        result = request_json(
            "/task/move",
            "POST",
            [{"taskId": args.task_id, "fromProjectId": args.from_project_id, "toProjectId": args.to_project_id}],
        )
    elif args.cmd == "move-tasks":
        result = request_json("/task/move", "POST", move_tasks_payload(args.tasks))
    elif args.cmd == "tasks":
        result = request_json("/task/filter", "POST", filter_payload(args))
    elif args.cmd == "completed-tasks":
        result = request_json("/task/completed", "POST", filter_payload(args, True))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
