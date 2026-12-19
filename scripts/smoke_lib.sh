# Shared helpers for smoke.sh (sourced). Requires bash + curl.
PASS=0; FAIL=0
BASE="${1:?usage: ./smoke.sh BASE_URL [...]}"; BASE="${BASE%/}"
check() { # name expected_status curl-args...
  local name="$1" exp="$2"; shift 2
  local code; code=$(curl -s -o /tmp/smoke_body -w '%{http_code}' --max-time 10 "$@")
  if [[ "$code" == "$exp" ]]; then echo "PASS  $name ($code)"; PASS=$((PASS+1));
  else echo "FAIL  $name (expected $exp, got $code) $(head -c 200 /tmp/smoke_body)"; FAIL=$((FAIL+1)); fi
}
contains() { # name text  (checks last body)
  if grep -q "$2" /tmp/smoke_body; then echo "PASS  $1"; PASS=$((PASS+1)); else echo "FAIL  $1 (missing '$2')"; FAIL=$((FAIL+1)); fi
}
finish() {
  echo "----"; echo "passed=$PASS failed=$FAIL"
  if [[ $FAIL -eq 0 ]]; then echo "ALL PASS"; exit 0; else echo "SOME CHECKS FAILED"; exit 1; fi
}
