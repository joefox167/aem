# Local runtime isolation

Save fixtures and outputs in the task runtime. `task.py run` provides `TMPDIR`, `TASK_RUNTIME_DIR`, `TASK_ARTIFACTS`, `TASK_BUILD_DIR`, and a per-task empty Docker config directory. It starts commands with an allowlisted environment, no inherited provider API or application credentials, and `KUBECONFIG=/dev/null`. Remember that CLI logins, user settings and files may live outside the process environment. For proprietary or untrusted work, use a credential-free OS/container workspace with only required files mounted, scoped model access, no production routes or Docker socket, and approved dependency egress.

- **Ports.** Bind on `127.0.0.1` and request an OS-assigned port when possible. Record the actual port in the plan. If using a fixed port, assign a unique one and let the server bind it directly so a collision fails cleanly.
- **SQLite and tests.** Use a new database under `TASK_RUNTIME_DIR`. Use fixture data and pytest temporary directories. Disable schedulers and outbound notifications for local server checks. Keep build output, app data and test artifacts out of the source tree.
- **Compose.** Use an explicitly named unique project (`docker compose -p "dev-$TASK_ID"`), task-local volumes and a loopback port override. Use a development-only Compose file and `--env-file /dev/null` so the CLI skips a production env file. Never mount a shared live volume, the Docker socket or a production config. Shared daemon access is privileged.
- **Kubernetes.** Use offline render/contract/schema checks for Fleet. If a live development cluster is needed and approved, use a separate kubeconfig with scoped credentials and an explicit development context and namespace. A namespace in the production cluster is outside this workflow.
- **Caches.** Shared immutable read caches can be reused. Put writable outputs, ephemeral databases, venvs, renderer directories and scratch files under the task runtime or use tool-created unique temporary directories.

## AEM example

From a leased task shell, use the task's venv and fixture configuration with an ephemeral port. The venv command needs Python's venv bootstrap (`python3.12-venv` on Ubuntu 24.04). A preprovisioned, task-local virtual environment also works.

```bash
python3 -m venv "$TASK_RUNTIME_DIR/venv"
"$TASK_RUNTIME_DIR/venv/bin/python" -m pip install -e '.[dev]'
AEM_DB_PATH="$TASK_RUNTIME_DIR/aem.db" AEM_CONFIG_FILE="$PWD/config/config.example.yaml" \
  AEM_SCHEDULER_ENABLED=false AEM_BASE_URL=http://127.0.0.1 \
  "$TASK_RUNTIME_DIR/venv/bin/python" -m uvicorn aem.main:app --host 127.0.0.1 --port 0
```

Omit manual poll or digest triggers during smoke tests. Tests use local fixtures. An editable install may leave ignored packaging metadata under the worktree, which the cleanup script will report for inspection.
