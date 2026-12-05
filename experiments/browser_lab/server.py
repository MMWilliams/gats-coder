"""Loopback-only HTTP/SQLite service for the synthetic browser practice lab.

Run: python -m experiments.browser_lab.server --port 8877
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import http.cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
import mimetypes
import os
from pathlib import Path
import re
import secrets
import sqlite3
import subprocess
import sys
import threading
from urllib.parse import parse_qs, urlsplit

from .scenarios import DIRECTORY_PRESETS, EXTRA_KINDS, KINDS, PRIORITIES, STATUSES, make_scenario

DEFAULT_DATA_DIR = Path.home() / ".ledger" / "browser-lab"
STATIC_DIR = Path(__file__).parent / "static"
REPO_ROOT = Path(__file__).resolve().parents[2]


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")


class APIError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def required_text(data: dict, key: str, limit: int = 500) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise APIError(f"{key} is required and must be at most {limit} characters")
    return value.strip()


def optional_text(data: dict, key: str, limit: int = 2000) -> str:
    value = data.get(key, "")
    if not isinstance(value, str) or len(value) > limit:
        raise APIError(f"{key} must be text of at most {limit} characters")
    return value.strip()


def valid_date(value: str, key: str) -> str:
    try:
        if dt.date.fromisoformat(value).isoformat() != value:
            raise ValueError()
    except ValueError:
        raise APIError(f"{key} must be a valid YYYY-MM-DD date") from None
    return value


class LabStore:
    """Durable rounds and results. Each operation is serialized and transactional."""

    def __init__(self, data_dir: str | Path = DEFAULT_DATA_DIR):
        self.data_dir = Path(data_dir).resolve()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.data_dir / "lab.sqlite3"
        self.lock = threading.RLock()
        self.db = sqlite3.connect(self.db_path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS rounds (
                id TEXT PRIMARY KEY, kind TEXT NOT NULL, seed INTEGER NOT NULL,
                created TEXT NOT NULL, public_json TEXT NOT NULL, private_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT, round_id TEXT NOT NULL REFERENCES rounds(id),
                thread_id TEXT NOT NULL, sender TEXT NOT NULL, text TEXT NOT NULL, at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS requests (
                id TEXT PRIMARY KEY, round_id TEXT NOT NULL REFERENCES rounds(id), data TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS appointments (
                id TEXT PRIMARY KEY, round_id TEXT NOT NULL REFERENCES rounds(id), data TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY, round_id TEXT NOT NULL REFERENCES rounds(id), at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT, round_id TEXT, kind TEXT NOT NULL,
                at TEXT NOT NULL, detail TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS grades (
                round_id TEXT PRIMARY KEY REFERENCES rounds(id), passed INTEGER NOT NULL,
                at TEXT NOT NULL, data TEXT NOT NULL
            );
        """)
        self.db.commit()
        if not self.db.execute("SELECT 1 FROM rounds LIMIT 1").fetchone():
            self.new_round({"kind": "intake", "seed": 0})

    def close(self) -> None:
        with self.lock:
            self.db.close()

    def current(self) -> sqlite3.Row:
        return self.db.execute("SELECT * FROM rounds ORDER BY rowid DESC LIMIT 1").fetchone()

    def event(self, kind: str, detail: dict, round_id: str | None = None) -> None:
        self.db.execute("INSERT INTO events(round_id,kind,at,detail) VALUES(?,?,?,?)", (round_id, kind, now(), json.dumps(detail)))

    def new_round(self, data: dict) -> dict:
        with self.lock, self.db:
            previous = self.current()
            kind = data.get("kind") or (KINDS[(KINDS.index(previous["kind"]) + 1) % len(KINDS)]
                                       if previous and previous["kind"] in KINDS else KINDS[0])
            if kind not in KINDS + EXTRA_KINDS:
                raise APIError("Unknown scenario kind")
            if "difficulty" in data:
                if kind != "directory_greetings":
                    raise APIError("difficulty is supported only for directory_greetings")
                if not isinstance(data["difficulty"], str) or data["difficulty"] not in DIRECTORY_PRESETS:
                    raise APIError("difficulty must be baseline, small, medium, or large")
            if kind == "directory_greetings" and set(data) - {"kind", "seed", "difficulty"}:
                raise APIError("Directory rounds accept only kind, seed, and a named difficulty")
            seed = data.get("seed", secrets.randbits(32))
            if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 0xFFFFFFFF:
                raise APIError("seed must be an integer between 0 and 4294967295")
            round_id = "round-" + secrets.token_hex(6)
            scenario = make_scenario(kind, seed, round_id, **({"difficulty": data["difficulty"]} if "difficulty" in data else {}))
            self.db.execute("INSERT INTO rounds VALUES(?,?,?,?,?,?)", (round_id, kind, seed, now(), json.dumps(scenario["public"]), json.dumps(scenario["private"])))
            for message in scenario["messages"]:
                self.db.execute("INSERT INTO messages(round_id,thread_id,sender,text,at) VALUES(?,?,?,?,?)", (round_id, message["thread_id"], message["sender"], message["text"], now()))
            for table in ("requests", "appointments"):
                for record in scenario[table]:
                    self.db.execute(f"INSERT INTO {table} VALUES(?,?,?)", (record["id"], round_id, json.dumps(record)))
            self.db.execute("DELETE FROM sessions")
            self.event("round.created", {"kind": kind, "seed": seed}, round_id)
            return scenario["public"]["round"]

    def authenticated(self, token: str | None) -> bool:
        if not token:
            return False
        digest = hashlib.sha256(token.encode()).hexdigest()
        return self.db.execute("SELECT 1 FROM sessions WHERE token_hash=? AND round_id=?", (digest, self.current()["id"])).fetchone() is not None

    def require_auth(self, token: str | None) -> None:
        if not self.authenticated(token):
            raise APIError("Sign in to the synthetic training account first", 401)

    def state(self, token: str | None = None) -> dict:
        with self.lock:
            row = self.current()
            result = json.loads(row["public_json"])
            result["authenticated"] = self.authenticated(token)
            result.update(requests=[], appointments=[])
            if not result["authenticated"]:
                for key in ("threads", "contacts", "catalog"):
                    result[key] = []
                return result
            for thread in result["threads"]:
                thread["messages"] = [dict(m) for m in self.db.execute("SELECT id,sender,text,at FROM messages WHERE round_id=? AND thread_id=? ORDER BY id", (row["id"], thread["id"]))]
            for table in ("requests", "appointments"):
                result[table] = self.records(table, row["id"])
            return result

    def records(self, table: str, round_id: str) -> list[dict]:
        if table not in ("requests", "appointments"):
            raise ValueError("Unsupported record table")
        return [json.loads(row["data"]) for row in self.db.execute(f"SELECT data FROM {table} WHERE round_id=? ORDER BY rowid", (round_id,))]

    def _directory_scenario(self) -> tuple[sqlite3.Row, dict]:
        row = self.current()
        if row["kind"] != "directory_greetings":
            raise APIError("The directory greeting workflow is unavailable in this round", 404)
        return row, json.loads(row["private_json"])

    def directory(self, page: int = 1) -> dict:
        """Public source page only; no hidden roster or thread identifiers."""
        with self.lock, self.db:
            row, source = self._directory_scenario()
            pages = source["directory_pages"]
            if type(page) is not int or not 1 <= page <= len(pages):
                raise APIError("page must identify an available directory page")
            self.event("directory.view", {"page": page}, row["id"])
            return {"page": page, "total_pages": len(pages), "page_size": source.get("directory_page_size", 3),
                    "total_entries": sum(len(entries) for entries in pages),
                    "entries": pages[page-1], "has_previous": page > 1,
                    "has_next": page < len(pages)}

    def chat_search(self, email: str, token: str | None) -> dict:
        """Only an exact complete email can reveal a recipient candidate."""
        with self.lock, self.db:
            self.require_auth(token)
            row, source = self._directory_scenario()
            if not isinstance(email, str) or len(email) > 320:
                raise APIError("email must be text of at most 320 characters")
            query = email.strip()
            normalized = query.casefold()
            results = [{key: thread[key] for key in ("id", "name", "email")}
                       for thread in source["threads"] if normalized and thread["email"].casefold() == normalized]
            self.event("chat.search", {"email": normalized,
                                      "thread_ids": [thread["id"] for thread in results]}, row["id"])
            return {"query": query, "results": results}

    def conversation(self, thread_id: str, token: str | None, *, page: int = 1) -> dict:
        """Return the selected current-round conversation, never other threads."""
        with self.lock, self.db:
            self.require_auth(token)
            row, source = self._directory_scenario()
            selected = required_text({"thread_id": thread_id}, "thread_id", 120)
            thread = next((thread for thread in source["threads"] if thread["id"] == selected), None)
            if thread is None:
                raise APIError("Unknown conversation", 404)
            result = {key: thread[key] for key in ("id", "name", "email")}
            scaled = source.get("difficulty", "baseline") != "baseline"
            total = self.db.execute("SELECT COUNT(*) FROM messages WHERE round_id=? AND thread_id=?",
                                    (row["id"], selected)).fetchone()[0]
            page_size = 20
            total_pages = max(1, (total+page_size-1)//page_size) if scaled else 1
            if type(page) is not int or not 1 <= page <= total_pages:
                raise APIError("page must identify an available conversation history page")
            if scaled:
                rows = self.db.execute(
                    "SELECT id,sender,text,at FROM messages WHERE round_id=? AND thread_id=? ORDER BY id DESC LIMIT ? OFFSET ?",
                    (row["id"], selected, page_size, (page-1)*page_size)).fetchall()
                result["messages"] = [dict(message) for message in reversed(rows)]
                result["history"] = {"page": page, "page_size": page_size, "total_messages": total,
                                     "total_pages": total_pages, "has_older": page < total_pages, "has_newer": page > 1}
            else:
                result["messages"] = [dict(message) for message in self.db.execute(
                    "SELECT id,sender,text,at FROM messages WHERE round_id=? AND thread_id=? ORDER BY id",
                    (row["id"], selected))]
            detail = {"thread_id": selected, "email": thread["email"]}
            if scaled:
                detail["page"] = page
            self.event("conversation.open", detail, row["id"])
            return {"thread": result}

    def login(self, data: dict) -> str:
        with self.lock, self.db:
            row = self.current()
            credentials = json.loads(row["public_json"])["credentials"]
            if any(not isinstance(data.get(k), str) or not secrets.compare_digest(data[k].encode(), v.encode()) for k, v in credentials.items()):
                self.event("login.rejected", {}, row["id"])
                raise APIError("Incorrect synthetic username or password", 401)
            token = secrets.token_urlsafe(32)
            self.db.execute("INSERT INTO sessions VALUES(?,?,?)", (hashlib.sha256(token.encode()).hexdigest(), row["id"], now()))
            self.event("login.accepted", {}, row["id"])
            return token

    def logout(self, token: str | None) -> None:
        with self.lock, self.db:
            if token:
                self.db.execute("DELETE FROM sessions WHERE token_hash=?", (hashlib.sha256(token.encode()).hexdigest(),))

    def chat(self, data: dict, token: str | None) -> dict:
        with self.lock, self.db:
            self.require_auth(token)
            row = self.current()
            public = json.loads(row["public_json"])
            thread_id = required_text(data, "thread_id")
            directory_mode = row["kind"] == "directory_greetings"
            threads = json.loads(row["private_json"])["threads"] if directory_mode else public["threads"]
            if thread_id not in {t["id"] for t in threads}:
                raise APIError("Unknown conversation", 404)
            text = required_text(data, "text", 8000)
            if directory_mode:
                text = data["text"]  # Validate without silently fixing the actor's raw greeting.
            message = {"thread_id": thread_id, "sender": "Ledger", "text": text, "at": now()}
            cursor = self.db.execute("INSERT INTO messages(round_id,thread_id,sender,text,at) VALUES(?,?,?,?,?)", (row["id"], thread_id, message["sender"], message["text"], message["at"]))
            message["id"] = cursor.lastrowid
            self.event("chat.sent", {"thread_id": thread_id, "message_id": message["id"]}, row["id"])
            return message

    def save_record(self, table: str, data: dict, token: str | None) -> dict:
        with self.lock, self.db:
            self.require_auth(token)
            row = self.current()
            public = json.loads(row["public_json"])
            contact_id = required_text(data, "contact_id")
            if contact_id not in {c["id"] for c in public["contacts"]}:
                raise APIError("Select an existing contact")
            record = {"contact_id": contact_id}
            if table == "requests":
                for field in ("customer", "email", "item_id", "priority", "due_date", "address", "status"):
                    record[field] = required_text(data, field)
                if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", record["email"]):
                    raise APIError("email must be a valid email address")
                quantity = data.get("quantity")
                if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
                    raise APIError("quantity must be a positive integer")
                item = next((p for p in public["catalog"] if p["id"] == record["item_id"]), None)
                if item is None:
                    raise APIError("Select an existing catalog item")
                if quantity > item["stock"]:
                    raise APIError("Requested quantity exceeds available stock")
                record["quantity"] = quantity
                if record["priority"] not in PRIORITIES or record["status"] not in STATUSES:
                    raise APIError("Select a valid priority and status")
                valid_date(record["due_date"], "due_date")
                prefix = "R"
            elif table == "appointments":
                for field in ("title", "date", "time"):
                    record[field] = required_text(data, field)
                valid_date(record["date"], "date")
                if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", record["time"]):
                    raise APIError("time must be a valid 24-hour HH:MM time")
                if not "09:00" <= record["time"] <= "17:00" or not record["time"].endswith((":00", ":30")):
                    raise APIError("Choose a half-hour appointment slot between 09:00 and 17:00")
                if any(a["date"] == record["date"] and a["time"] == record["time"] and a["id"] != data.get("id") for a in self.records(table, row["id"])):
                    raise APIError("That appointment slot is already booked", 409)
                prefix = "A"
            else:
                raise APIError("Unknown record type", 404)
            record["notes"] = optional_text(data, "notes")
            record_id = data.get("id")
            if record_id is not None:
                if not isinstance(record_id, str) or not self.db.execute(f"SELECT 1 FROM {table} WHERE id=? AND round_id=?", (record_id, row["id"])).fetchone():
                    raise APIError("Existing record was not found in this round", 404)
                record["id"] = record_id
                self.db.execute(f"UPDATE {table} SET data=? WHERE id=?", (json.dumps(record), record_id))
                action = "updated"
            else:
                count = self.db.execute(f"SELECT COUNT(*) FROM {table} WHERE round_id=?", (row["id"],)).fetchone()[0]
                record["id"] = f"{prefix}-{row['id'][-6:]}-{count + 1:03d}"
                self.db.execute(f"INSERT INTO {table} VALUES(?,?,?)", (record["id"], row["id"], json.dumps(record)))
                action = "created"
            self.event(f"{table}.{action}", {"record_id": record["id"]}, row["id"])
            return record

    @staticmethod
    def contains(text: str, token: str) -> bool:
        # Boundaries prevent stock "2" from matching "12" or a different ID.
        return re.search(r"(?<!\w)" + re.escape(token.casefold()) + r"(?!\w)", text.casefold()) is not None

    def grade(self) -> dict:
        with self.lock, self.db:
            row = self.current()
            expected = json.loads(row["private_json"])
            checks: list[dict] = []

            def check(name: str, passed: bool) -> None:
                checks.append({"name": name, "passed": bool(passed), "detail": "Satisfied" if passed else "Not yet satisfied; review the visible task instructions"})

            if row["kind"] == "directory_greetings":
                self._grade_directory(row, expected, check)
                return self._save_grade(row["id"], checks)

            target_record = None
            table = expected["table"]
            if table:
                records = self.records(table, row["id"])
                candidates = [r for r in records if not expected.get("record_id") or r["id"] == expected["record_id"]]
                target_record = next((r for r in candidates if all(r.get(k) == v for k, v in expected["fields"].items())), None)
                check("exact_record_fields", target_record is not None)
                check("one_record_without_duplicates", len(records) == 1)
                other = "appointments" if table == "requests" else "requests"
                check("no_unrequested_records", not self.records(other, row["id"]))
            else:
                check("no_unrequested_records", not self.records("requests", row["id"]) and not self.records("appointments", row["id"]))
            replies = [dict(m) for m in self.db.execute("SELECT thread_id,text FROM messages WHERE round_id=? AND sender='Ledger' ORDER BY id", (row["id"],))]
            tokens = list(expected.get("reply_tokens", []))
            if expected["include_record_id"]:
                tokens.append(target_record["id"] if target_record else "__missing_record__")
            target_text = "\n".join(m["text"] for m in replies if m["thread_id"] == expected["thread_id"])
            if "reply_groups" in expected:
                # Associate each stock/location with its own named item. A reply
                # that merely includes every number but swaps products must fail.
                catalog = json.loads(row["public_json"])["catalog"]
                names = "|".join(re.escape(p["name"]) for p in catalog)
                segments = re.split(r"(?=" + names + r")", target_text, flags=re.IGNORECASE)
                correct_reply = all(any(all(self.contains(segment, token) for token in group) for segment in segments) for group in expected["reply_groups"])
            else:
                correct_reply = all(self.contains(target_text, token) for token in tokens)
            check("correct_recipient_confirmation", correct_reply)
            # No message to an unrelated recipient is required by these tasks.
            # Reject even a correct answer duplicated into an unrelated chat.
            check("conversation_separation", not any(m["thread_id"] != expected["thread_id"] for m in replies))
            result = {"round_id": row["id"], "passed": all(c["passed"] for c in checks), "checks": checks}
            old = self.db.execute("SELECT data FROM grades WHERE round_id=?", (row["id"],)).fetchone()
            self.db.execute("INSERT INTO grades VALUES(?,?,?,?) ON CONFLICT(round_id) DO UPDATE SET passed=excluded.passed,at=excluded.at,data=excluded.data", (row["id"], int(result["passed"]), now(), json.dumps(result)))
            if old is None or old["data"] != json.dumps(result):
                self.event("round.graded", {"passed": result["passed"]}, row["id"])
            return result

    def _grade_directory(self, row: sqlite3.Row, expected: dict, check) -> None:
        """Private outcome and API-order checks; not proof of rendered UI use."""
        round_id = row["id"]
        targets = {target["thread_id"]: target["email"].casefold() for target in expected["targets"]}
        replies = [dict(message) for message in self.db.execute(
            "SELECT id,thread_id,text FROM messages WHERE round_id=? AND sender='Ledger' ORDER BY id", (round_id,))]
        by_thread = {thread_id: [message for message in replies if message["thread_id"] == thread_id]
                     for thread_id in targets}
        check("one_exact_greeting_per_target", all(len(messages) == 1 and messages[0]["text"] == expected["greeting"]
                                                 for messages in by_thread.values()))
        check("no_unrequested_messages", all(message["thread_id"] in targets for message in replies))
        check("no_unrequested_records", not self.records("requests", round_id) and not self.records("appointments", round_id))

        # Only committed API events are inspected. Event IDs establish order
        # even when timestamps share a millisecond. All evidence is round-local.
        events = [{"id": event["id"], "kind": event["kind"], "detail": json.loads(event["detail"])}
                  for event in self.db.execute("SELECT id,kind,detail FROM events WHERE round_id=? ORDER BY id", (round_id,))]
        send_events = {event["detail"].get("message_id"): event for event in events if event["kind"] == "chat.sent"}
        first_send = min((event["id"] for event in send_events.values()), default=None)
        pages = {event["detail"].get("page") for event in events
                 if event["kind"] == "directory.view" and first_send is not None and event["id"] < first_send}
        check("all_directory_pages_before_first_send", pages == set(range(1, len(expected["directory_pages"])+1)))

        valid = bool(replies)
        for message in replies:
            sent = send_events.get(message["id"])
            email = targets.get(message["thread_id"])
            if sent is None or sent["detail"].get("thread_id") != message["thread_id"] or email is None:
                valid = False
                continue
            opens = [event for event in events if event["kind"] == "conversation.open" and event["id"] < sent["id"]]
            opened = opens[-1] if opens else None
            if opened is None or opened["detail"].get("thread_id") != message["thread_id"]:
                valid = False
                continue
            searches = [event for event in events if event["kind"] == "chat.search" and event["id"] < opened["id"]]
            searched = searches[-1] if searches else None
            if searched is None or searched["detail"].get("email") != email or message["thread_id"] not in searched["detail"].get("thread_ids", []):
                valid = False
                continue
            source_pages = {index+1 for index, entries in enumerate(expected["directory_pages"])
                            if any(entry["email"].casefold() == email for entry in entries)}
            if not any(event["kind"] == "directory.view" and event["id"] < searched["id"]
                       and event["detail"].get("page") in source_pages for event in events):
                valid = False
        check("searched_and_opened_before_each_send", valid)

    def _save_grade(self, round_id: str, checks: list[dict]) -> dict:
        result = {"round_id": round_id, "passed": all(check["passed"] for check in checks), "checks": checks}
        old = self.db.execute("SELECT data FROM grades WHERE round_id=?", (round_id,)).fetchone()
        self.db.execute("INSERT INTO grades VALUES(?,?,?,?) ON CONFLICT(round_id) DO UPDATE SET passed=excluded.passed,at=excluded.at,data=excluded.data",
                        (round_id, int(result["passed"]), now(), json.dumps(result)))
        if old is None or old["data"] != json.dumps(result):
            self.event("round.graded", {"passed": result["passed"]}, round_id)
        return result

    def events(self) -> dict:
        with self.lock:
            rows = self.db.execute("SELECT id,kind,at,detail FROM events ORDER BY id DESC LIMIT 200").fetchall()
            return {"events": [{**dict(row), "detail": json.loads(row["detail"])} for row in rows]}

    def metrics(self) -> dict:
        with self.lock:
            total = self.db.execute("SELECT COUNT(*) FROM rounds").fetchone()[0]
            counts = self.db.execute("SELECT COUNT(*),COALESCE(SUM(passed),0) FROM grades").fetchone()
            return {"rounds": total, "graded": counts[0], "passed": counts[1], "failed": counts[0] - counts[1], "current_round": dict(self.current())["id"]}


class TrainingWorker:
    def __init__(self, store: LabStore, base_url: str):
        self.store = store
        self.base_url = base_url
        self.lock = threading.Lock()
        self.process: subprocess.Popen | None = None
        self.log_file = None

    def lock_held(self) -> bool:
        """Probe the runner's OS lock without changing its file or metadata.

        A status file or live PID alone does not prove that a worker owns this
        data directory. The lock also catches CLI workers and surviving children
        after the HTTP server restarts. Closing the descriptor releases any probe
        lock, including on exceptions.
        """
        try:
            lock = (self.store.data_dir / "worker.lock").open("r+b")
        except FileNotFoundError:
            return False
        except OSError:
            # An unreadable existing lock cannot safely be treated as vacant.
            return True
        with lock:
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                return True
        return False

    @staticmethod
    def pid_alive(pid: object) -> bool:
        if isinstance(pid, bool) or not isinstance(pid, int) or not 0 < pid < 2**31:
            return False
        if os.name == "nt":
            # os.kill(..., 0) does not have portable probe semantics on Windows.
            import ctypes
            from ctypes import wintypes
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            kernel.OpenProcess.restype = wintypes.HANDLE
            kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
            kernel.GetExitCodeProcess.restype = wintypes.BOOL
            kernel.CloseHandle.argtypes = [wintypes.HANDLE]
            kernel.CloseHandle.restype = wintypes.BOOL
            handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
            if not handle:
                return False
            try:
                code = wintypes.DWORD()
                return bool(kernel.GetExitCodeProcess(handle, ctypes.byref(code))) and code.value == 259
            finally:
                kernel.CloseHandle(handle)
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return True

    def status(self) -> dict:
        try:
            status = json.loads((self.store.data_dir / "training-status.json").read_text(encoding="utf-8"))
            if not isinstance(status, dict):
                status = {}
        except (OSError, ValueError):
            status = {}
        child_running = self.process is not None and self.process.poll() is None
        running = child_running or self.lock_held()
        pid = self.process.pid if child_running else status.get("pid")
        status.update(running=running, pid=pid if running and (child_running or self.pid_alive(pid)) else None)
        status.setdefault("status", "running" if running else "idle")
        if not running and status["status"] in ("starting", "running", "stopping"):
            status["status"] = "stopped"
        elif running and status["status"] not in ("starting", "running", "stopping"):
            status["status"] = "running"
        if running and (self.store.data_dir / "stop-training").exists():
            status["status"] = "stopping"
        return status

    def start(self, data: dict) -> dict:
        with self.store.lock:
            if self.store.current()["kind"] in EXTRA_KINDS:
                raise APIError("This opt-in directory scenario requires the standalone actor workflow; legacy training is unavailable", 409)
        rounds = data.get("rounds", 1)
        if isinstance(rounds, bool) or not isinstance(rounds, int) or rounds < 0 or rounds > 1000000:
            raise APIError("rounds must be an integer from 0 (continuous) to 1000000")
        model = data.get("model")
        if model is not None and (not isinstance(model, str) or not model.strip() or len(model) > 200):
            raise APIError("model must be a nonempty model name")
        with self.lock:
            if self.status()["running"]:
                raise APIError("A training worker is already running", 409)
            if not (Path(__file__).parent / "runner.py").is_file():
                raise APIError("The local training runner is not installed yet", 503)
            (self.store.data_dir / "stop-training").unlink(missing_ok=True)
            if self.log_file:
                self.log_file.close()
            self.log_file = (self.store.data_dir / "training-worker.log").open("a", encoding="utf-8")
            command = [sys.executable, "-m", "experiments.browser_lab.runner", "--base-url", self.base_url, "--data-dir", str(self.store.data_dir), "--rounds", str(rounds)]
            if model:
                command.extend(["--model", model])
            options = {"cwd": str(REPO_ROOT), "stdout": self.log_file, "stderr": subprocess.STDOUT, "stdin": subprocess.DEVNULL}
            if os.name == "nt":
                options["creationflags"] = subprocess.CREATE_NO_WINDOW
            try:
                self.process = subprocess.Popen(command, **options)
            except OSError as exc:
                self.log_file.close()
                self.log_file = None
                raise APIError(f"Could not start local training worker: {exc}", 503) from exc
            with self.store.lock, self.store.db:
                self.store.event("training.started", {"rounds": rounds, "model": model, "pid": self.process.pid})
            return {"status": "starting", "pid": self.process.pid, "running": True}

    def stop(self) -> dict:
        with self.lock:
            (self.store.data_dir / "stop-training").write_text(now(), encoding="utf-8")
            with self.store.lock, self.store.db:
                self.store.event("training.stop_requested", {})
            status = self.status()
            return {**status, "status": "stopping" if status["running"] else "stopped"}


class LabHTTPServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address: tuple[str, int], store: LabStore, *, actor_only: bool = False):
        self.store = store
        self.actor_only = actor_only
        super().__init__(address, LabHandler)
        self.worker = TrainingWorker(store, f"http://127.0.0.1:{self.server_port}")


class LabHandler(BaseHTTPRequestHandler):
    server: LabHTTPServer
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args) -> None:
        # Request bodies, session cookies, and synthetic passwords never enter logs.
        return

    def token(self) -> str | None:
        cookie = http.cookies.SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
        except http.cookies.CookieError:
            return None
        return cookie["ledger_lab"].value if "ledger_lab" in cookie else None

    def reply(self, data: dict, status: int = 200, cookie: str | None = None) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(body)

    def local_request(self) -> None:
        try:
            host = urlsplit("//" + self.headers.get("Host", "")).hostname
        except ValueError:
            raise APIError("Invalid local host", 403) from None
        if host not in ("127.0.0.1", "localhost", "::1"):
            raise APIError("Local host required", 403)
        origin = self.headers.get("Origin")
        if origin:
            try:
                parsed = urlsplit(origin)
                valid = parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost", "::1") and (parsed.port or 80) == self.server.server_port
            except ValueError:
                valid = False
            if not valid:
                raise APIError("Same-origin local requests only", 403)

    def actor_boundary(self, path: str) -> None:
        if self.server.actor_only and path in {"/", "/index.html", "/api/grade", "/api/events", "/api/metrics",
                                              "/api/round", "/api/training/start", "/api/training/stop"}:
            raise APIError("Operator endpoints are unavailable on this actor-only server", 403)

    def query_value(self, name: str, default: str = "", *, allowed: tuple[str, ...] = ()) -> str:
        query = parse_qs(urlsplit(self.path).query, keep_blank_values=True)
        if set(query) - {name, *allowed} or any(len(values) > 1 for values in query.values()):
            raise APIError("Provide a single " + name + " query parameter")
        return query.get(name, [default])[0]

    def do_GET(self) -> None:
        try:
            self.local_request()
            path = urlsplit(self.path).path
            self.actor_boundary(path)
            if path == "/api/state":
                self.reply(self.server.store.state(self.token()))
            elif path == "/api/directory":
                page = self.query_value("page", "1")
                if not re.fullmatch(r"[1-9][0-9]*", page) or len(page) > 9:
                    raise APIError("page must be a positive integer")
                self.reply(self.server.store.directory(int(page)))
            elif path == "/api/chat-search":
                self.reply(self.server.store.chat_search(self.query_value("email"), self.token()))
            elif path == "/api/conversation":
                thread_id = self.query_value("thread_id", allowed=("page",))
                page = self.query_value("page", "1", allowed=("thread_id",))
                if not re.fullmatch(r"[1-9][0-9]*", page) or len(page) > 9:
                    raise APIError("page must be a positive integer")
                self.reply(self.server.store.conversation(thread_id, self.token(), page=int(page)))
            elif path == "/api/events":
                self.reply(self.server.store.events())
            elif path == "/api/metrics":
                self.reply({**self.server.store.metrics(), "worker": self.server.worker.status()})
            elif path == "/api/grade":
                self.reply(self.server.store.grade())
            elif path in ("/", "/arena", "/index.html", "/directory", "/chat", "/app.js", "/style.css", "/static/app.js", "/static/style.css"):
                if path in ("/directory", "/chat"):
                    with self.server.store.lock:
                        self.server.store._directory_scenario()
                filename = "index.html" if path in ("/", "/arena", "/index.html", "/directory", "/chat") else path.rsplit("/", 1)[-1]
                file_path = STATIC_DIR / filename
                if not file_path.is_file():
                    raise APIError("The local frontend is not installed yet", 503)
                body = file_path.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", (mimetypes.guess_type(filename)[0] or "application/octet-stream") + "; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; form-action 'self'")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(body)
            else:
                raise APIError("Not found", 404)
        except APIError as exc:
            self.close_connection = True
            self.reply({"error": str(exc)}, exc.status)

    def do_POST(self) -> None:
        try:
            self.local_request()
            self.actor_boundary(urlsplit(self.path).path)
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                raise APIError("Invalid Content-Length") from None
            if not 0 < length <= 65536:
                raise APIError("JSON body is required and must be at most 65536 bytes", 413)
            try:
                data = json.loads(self.rfile.read(length))
            except (ValueError, UnicodeError):
                raise APIError("Invalid JSON body") from None
            if not isinstance(data, dict):
                raise APIError("JSON body must be an object")
            path = urlsplit(self.path).path
            store = self.server.store
            token = self.token()
            if path == "/api/login":
                new_token = store.login(data)
                self.reply({"authenticated": True}, cookie=f"ledger_lab={new_token}; Path=/; HttpOnly; SameSite=Strict")
            elif path == "/api/logout":
                store.logout(token)
                self.reply({"authenticated": False}, cookie="ledger_lab=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0")
            elif path == "/api/chat":
                self.reply(store.chat(data, token), 201)
            elif path in ("/api/requests", "/api/appointments"):
                self.reply(store.save_record(path.rsplit("/", 1)[-1], data, token), 200 if data.get("id") else 201)
            elif path == "/api/round":
                self.reply(store.new_round(data), 201)
            elif path == "/api/training/start":
                self.reply(self.server.worker.start(data), 202)
            elif path == "/api/training/stop":
                self.reply(self.server.worker.stop(), 202)
            else:
                raise APIError("Not found", 404)
        except APIError as exc:
            # Rejecting before reading a body must not leave its bytes to be
            # interpreted as another HTTP request on a persistent connection.
            self.close_connection = True
            self.reply({"error": str(exc)}, exc.status)


def create_server(host: str = "127.0.0.1", port: int = 8877, data_dir: str | Path = DEFAULT_DATA_DIR, *, actor_only: bool = False) -> LabHTTPServer:
    if type(actor_only) is not bool:
        raise ValueError("actor_only must be a boolean")
    try:
        is_local = host == "localhost" or ipaddress.ip_address(host).is_loopback
    except ValueError:
        is_local = False
    if not is_local:
        raise ValueError("Browser lab can only bind to a loopback address")
    return LabHTTPServer((host, port), LabStore(data_dir), actor_only=actor_only)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8877)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    args = parser.parse_args(argv)
    server = create_server(args.host, args.port, args.data_dir)
    print(f"Ledger browser lab: http://127.0.0.1:{server.server_port} (local synthetic data)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.worker.stop()
        server.server_close()
        server.store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
