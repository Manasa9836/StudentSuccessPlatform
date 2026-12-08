"""A tiny in-memory stand-in for Supabase, used ONLY by the automated tests.
It does not enforce Row Level Security, so RLS must be tested on real Supabase."""
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace


class Resp:
    def __init__(self, data): self.data = data


class Query:
    def __init__(self, db, name):
        self.db, self.name = db, name
        self.mode, self.payload, self.filters = "select", None, []
        self._order, self._limit = [], None

    def select(self, *_): self.mode = "select"; return self
    def insert(self, payload): self.mode, self.payload = "insert", payload; return self
    def update(self, payload): self.mode, self.payload = "update", payload; return self
    def delete(self): self.mode = "delete"; return self
    def eq(self, c, v): self.filters.append((c, "eq", v)); return self
    def gte(self, c, v): self.filters.append((c, "gte", v)); return self
    def lte(self, c, v): self.filters.append((c, "lte", v)); return self
    def in_(self, c, v): self.filters.append((c, "in", v)); return self
    def order(self, c, desc=False): self._order.append((c, desc)); return self
    def limit(self, n): self._limit = n; return self

    def _match(self, row):
        for c, op, v in self.filters:
            x = row.get(c)
            if op == "eq" and str(x) != str(v) and not (x is None and v is None):
                return False
            if op == "gte" and not (x is not None and str(x) >= str(v)): return False
            if op == "lte" and not (x is not None and str(x) <= str(v)): return False
            if op == "in" and x not in v: return False
        return True

    def execute(self):
        rows = self.db.setdefault(self.name, [])
        now = datetime.now(timezone.utc).isoformat()
        if self.mode == "insert":
            items = self.payload if isinstance(self.payload, list) else [self.payload]
            out = []
            for item in items:
                row = {"id": str(uuid.uuid4()), "created_at": now, "updated_at": now, **item}
                rows.append(row); out.append(dict(row))
            return Resp(out)
        matched = [r for r in rows if self._match(r)]
        if self.mode == "update":
            for r in matched: r.update(self.payload)
            return Resp([dict(r) for r in matched])
        if self.mode == "delete":
            for r in matched: rows.remove(r)
            return Resp([dict(r) for r in matched])
        out = [dict(r) for r in matched]
        for c, desc in reversed(self._order):
            out.sort(key=lambda r: (r.get(c) is None, r.get(c)), reverse=desc)
        return Resp(out[: self._limit] if self._limit else out)


class Bucket:
    def __init__(self, files): self.files = files
    def upload(self, path, file, file_options=None): self.files[path] = file
    def download(self, path): return self.files[path]
    def remove(self, paths):
        for p in paths: self.files.pop(p, None)


class FakeClient:
    def __init__(self):
        self.db, self.files = {}, {}
        self.storage = SimpleNamespace(from_=lambda b: Bucket(self.files))
        self.auth = SimpleNamespace(sign_out=lambda: None)
    def table(self, name): return Query(self.db, name)
