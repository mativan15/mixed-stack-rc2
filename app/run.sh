#!/bin/bash
### COMMON SETUP; DO NOT MODIFY ###
set -e
# --- CONFIGURE THIS SECTION ---
# Replace this with your command to run all tests
run_all_tests() {
  echo "Running all tests..."
  # Resolve the real directory of this script (PATH symlink e.g. /usr/local/bin/run_tests -> /eval_assets/run_tests).
  _script_real_dir() {
    local source="${BASH_SOURCE[0]}"
    while [[ -h "$source" ]]; do
      local dir
      dir="$(cd -P "$(dirname "$source")" && pwd)"
      source="$(readlink "$source")"
      [[ $source != /* ]] && source="${dir}/${source}"
    done
    (cd -P "$(dirname "$source")" && pwd)
  }
  _RESOLVED_SCRIPT_DIR="$(_script_real_dir)"

  # Docker evaluator: tests live in /eval_assets, agent code in /app (not under the script dir).
  _EVAL_DOCKER=0
  if [[ -f /eval_assets/tests/package.json ]]; then
    _EVAL_DOCKER=1
    _APP_ROOT="/eval_assets"
    _TESTS_DIR="/eval_assets/tests"
    _WORKSPACE_ROOT="/app"
    export RC2_WORKSPACE_ROOT="${_WORKSPACE_ROOT}"
  else
    _APP_ROOT="${_RESOLVED_SCRIPT_DIR}"
    _TESTS_DIR="${_APP_ROOT}/tests"
    _WORKSPACE_ROOT="${_APP_ROOT}"
    unset RC2_WORKSPACE_ROOT 2>/dev/null || true
  fi

  if [[ ! -f "${_TESTS_DIR}/package.json" ]]; then
    echo "ERROR: Vitest project not found at ${_TESTS_DIR}" >&2
    exit 1
  fi
  # Local monorepo: require apps/api. Docker eval "before" may have empty /app — Vitest still runs (layout failures).
  if [[ "${_EVAL_DOCKER}" -eq 0 ]] && [[ ! -d "${_WORKSPACE_ROOT}/apps/api" ]]; then
    echo "ERROR: API package not found at ${_WORKSPACE_ROOT}/apps/api (expected monorepo with apps/api/)." >&2
    exit 1
  fi

  # Optional env files (shell-style KEY=value; later files override earlier).
  _load_env_file() {
    local f="$1"
    if [[ -f "$f" ]]; then
      echo "Loading environment from ${f}"
      set -a
      # shellcheck disable=SC1090
      source "$f"
      set +a
    fi
  }
  _load_env_file "${_WORKSPACE_ROOT}/.env"
  _load_env_file "${_TESTS_DIR}/.env"

  # npm ci can fail with ENOTEMPTY on macOS if node_modules was partially updated; recover cleanly.
  _npm_ci_or_install() {
    local _dir="$1"
    local _label="$2"
    (
      cd "${_dir}" || exit 1
      if [[ -f package-lock.json ]]; then
        if npm ci; then
          exit 0
        fi
        echo "WARN: npm ci failed in ${_label} (often ENOTEMPTY); removing node_modules and running npm install..." >&2
        rm -rf node_modules
        npm install
      else
        npm install
      fi
    )
  }

  # Default Postgres URL if still unset (override via env or .env above).
  # Matches: docker run -e POSTGRES_PASSWORD=test -e POSTGRES_DB=rc2 -p 55432:5432 postgres:15
  if [[ -z "${DATABASE_URL:-}" ]]; then
    export DATABASE_URL='postgresql://postgres:test@127.0.0.1:55432/rc2'
    echo "DATABASE_URL not set; using default: ${DATABASE_URL}"
  else
    echo "Using DATABASE_URL from environment or .env"
  fi

  echo "Installing workspace dependencies at ${_WORKSPACE_ROOT}..."
  if [[ -f "${_WORKSPACE_ROOT}/package.json" ]]; then
    _npm_ci_or_install "${_WORKSPACE_ROOT}" "workspace"
  fi

  echo "Installing test runner dependencies at ${_TESTS_DIR}..."
  _npm_ci_or_install "${_TESTS_DIR}" "tests"
  cd "${_TESTS_DIR}"

  _PRISMA_SCHEMA="apps/api/prisma/schema.prisma"
  if [[ -f "${_WORKSPACE_ROOT}/apps/api/prisma/schema.prisma" ]]; then
    echo "Applying Prisma migrations..."
    (cd "${_WORKSPACE_ROOT}" && npx prisma migrate deploy --schema="${_PRISMA_SCHEMA}")
    echo "Generating Prisma client..."
    (cd "${_WORKSPACE_ROOT}" && npx prisma generate --schema="${_PRISMA_SCHEMA}")
  else
    echo "Skipping Prisma migrate/generate (no schema at ${_WORKSPACE_ROOT}/apps/api/prisma/schema.prisma)." >&2
  fi

  echo "Also saving full Vitest output to ${_APP_ROOT}/vitest.stdout and ${_APP_ROOT}/vitest.stderr"
  # Default reporter only (parsing.py expects Vitest ~2.x human-readable lines, not JSON).
  # tee duplicates streams so the summary still appears on the console.
  set +e
  npx vitest run \
    > >(tee "${_APP_ROOT}/vitest.stdout") \
    2> >(tee "${_APP_ROOT}/vitest.stderr" >&2)
  _vitest_exit=$?
  set -e
  if [[ -f "${_APP_ROOT}/parsing.py" ]]; then
    python3 "${_APP_ROOT}/parsing.py" "${_APP_ROOT}/vitest.stdout" "${_APP_ROOT}/vitest.stderr" "${_APP_ROOT}/results.json" || true
  fi
  return "${_vitest_exit}"
}
# --- END CONFIGURATION SECTION ---
### COMMON EXECUTION; DO NOT MODIFY ###
run_all_tests
