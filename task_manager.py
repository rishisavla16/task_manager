import json
import uuid
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

PRIORITIES = ["Low", "Medium", "High"]
STATUSES = ["Pending", "In Progress", "Completed"]


class TaskManagerError(Exception):
    pass


class TaskNotFoundError(TaskManagerError):
    pass


class DuplicateTaskError(TaskManagerError):
    pass


class StorageError(TaskManagerError):
    pass


class TaskManager:
    def __init__(self, storage_path="tasks.json"):
        self.storage_path = Path(storage_path)
        self.tasks = self._load()

    def create_task(
        self,
        title,
        description="",
        priority="Medium",
        status="Pending",
        due_date=None,
    ):
        task = self._build_task(
            str(uuid.uuid4()), title, description, priority, status, due_date
        )
        if any(self._same_details(existing, task) for existing in self.tasks):
            raise DuplicateTaskError("An identical task already exists.")

        self.tasks.append(task)
        self._save()
        return task

    def update_task(self, task_id, **changes):
        fields = {"title", "description", "priority", "status", "due_date"}
        if not changes or changes.keys() - fields:
            raise ValueError("Provide valid task fields to update.")

        index = self._find_index(task_id)
        current = self.tasks[index]
        updated = self._build_task(
            task_id,
            changes.get("title", current["title"]),
            changes.get("description", current["description"]),
            changes.get("priority", current["priority"]),
            changes.get("status", current["status"]),
            changes.get("due_date", current["due_date"]),
        )
        self.tasks[index] = updated
        self._save()
        return updated

    def find_tasks(self, title="", status=None, priority=None):
        title = title.strip().casefold()
        if status:
            status = self._choice(status, STATUSES, "status")
        if priority:
            priority = self._choice(priority, PRIORITIES, "priority")

        return [
            task
            for task in self.tasks
            if title in task["title"].casefold()
            and (not status or task["status"] == status)
            and (not priority or task["priority"] == priority)
        ]

    def _build_task(self, task_id, title, description, priority, status, due_date):
        return {
            "id": task_id,
            "title": self._title(title),
            "description": self._description(description),
            "priority": self._choice(priority, PRIORITIES, "priority"),
            "status": self._choice(status, STATUSES, "status"),
            "due_date": self._due_date(due_date),
        }

    def _find_index(self, task_id):
        for index, task in enumerate(self.tasks):
            if task["id"] == task_id:
                return index
        raise TaskNotFoundError(f"No task found with ID '{task_id}'.")

    def _load(self):
        if not self.storage_path.exists():
            return []
        try:
            data = json.loads(self.storage_path.read_text(encoding="utf-8"))
            if not isinstance(data, list):
                raise ValueError("the file must contain a JSON list")
            return [
                self._build_task(
                    str(item["id"]),
                    item["title"],
                    item["description"],
                    item["priority"],
                    item["status"],
                    item.get("due_date"),
                )
                for item in data
            ]
        except (OSError, KeyError, TypeError, ValueError) as error:
            raise StorageError(f"Could not read tasks: {error}") from error

    def _save(self):
        temporary_path = self.storage_path.with_name(self.storage_path.name + ".tmp")
        try:
            self.storage_path.parent.mkdir(parents=True, exist_ok=True)
            temporary_path.write_text(
                json.dumps(self.tasks, indent=2) + "\n", encoding="utf-8"
            )
            temporary_path.replace(self.storage_path)
        except OSError as error:
            raise StorageError(f"Could not save tasks: {error}") from error

    @staticmethod
    def _same_details(first, second):
        fields = ("title", "description", "priority", "status", "due_date")
        return all(first[field] == second[field] for field in fields)

    @staticmethod
    def _title(value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Title is required and cannot be blank.")
        return value.strip()

    @staticmethod
    def _description(value):
        if not isinstance(value, str):
            raise ValueError("Description must be text.")
        return value.strip()

    @staticmethod
    def _choice(value, choices, field):
        if isinstance(value, str):
            for choice in choices:
                if choice.casefold() == value.strip().casefold():
                    return choice
        raise ValueError(f"Invalid {field}. Choose: {', '.join(choices)}.")

    @staticmethod
    def _due_date(value):
        if value is None or value == "":
            return None
        try:
            return date.fromisoformat(value.strip()).isoformat()
        except (AttributeError, TypeError, ValueError) as error:
            raise ValueError("Due date must use YYYY-MM-DD format.") from error


def run_server():
    web_directory = Path(__file__).with_name("web")
    static_files = {
        "/": ("index.html", "text/html; charset=utf-8"),
        "/styles.css": ("styles.css", "text/css; charset=utf-8"),
        "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    }

    class RequestHandler(BaseHTTPRequestHandler):
        def _send_json(self, status, data):
            body = json.dumps(data).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_error(self, error):
            if isinstance(error, TaskNotFoundError):
                status = 404
            elif isinstance(error, DuplicateTaskError):
                status = 409
            elif isinstance(error, StorageError):
                status = 500
            else:
                status = 400
            self._send_json(status, {"error": str(error)})

        def _read_json(self):
            length = int(self.headers.get("Content-Length", "0"))
            if length > 1_000_000:
                raise ValueError("Request body is too large.")
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError("Request body must be a JSON object.")
            return data

        def _send_static(self, filename, content_type):
            try:
                body = (web_directory / filename).read_bytes()
            except OSError as error:
                self._send_json(500, {"error": f"Could not read the web page: {error}"})
                return
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            parsed = urlparse(self.path)
            if parsed.path in static_files:
                filename, content_type = static_files[parsed.path]
                self._send_static(filename, content_type)
                return
            if parsed.path != "/api/tasks":
                self._send_json(404, {"error": "Not found."})
                return
            filters = parse_qs(parsed.query)
            try:
                tasks = TaskManager().find_tasks(
                    filters.get("search", [""])[0],
                    filters.get("status", [None])[0],
                    filters.get("priority", [None])[0],
                )
                self._send_json(200, {"tasks": tasks})
            except (TaskManagerError, ValueError) as error:
                self._send_error(error)

        def do_POST(self):
            if urlparse(self.path).path != "/api/tasks":
                self._send_json(404, {"error": "Not found."})
                return
            try:
                task = TaskManager().create_task(**self._read_json())
                self._send_json(201, {"task": task})
            except (TaskManagerError, TypeError, ValueError) as error:
                self._send_error(error)

        def do_PATCH(self):
            prefix = "/api/tasks/"
            path = urlparse(self.path).path
            task_id = path[len(prefix):] if path.startswith(prefix) else ""
            if not task_id or "/" in task_id:
                self._send_json(404, {"error": "Not found."})
                return
            try:
                task = TaskManager().update_task(task_id, **self._read_json())
                self._send_json(200, {"task": task})
            except (TaskManagerError, TypeError, ValueError) as error:
                self._send_error(error)

    server = ThreadingHTTPServer(("127.0.0.1", 8000), RequestHandler)
    print("The Task Manager is running at http://127.0.0.1:8000")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nTask Manager stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    run_server()
