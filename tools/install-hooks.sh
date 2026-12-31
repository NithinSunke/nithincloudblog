#!/bin/sh
# Runs tools/check.py before every `git push` and stops the push if it finds errors.
cd "$(dirname "$0")/.." || exit 1
cat > .git/hooks/pre-push <<'HOOK'
#!/bin/sh
python3 tools/check.py || { echo "\nPush blocked: fix the errors above (or git push --no-verify to skip)."; exit 1; }
HOOK
chmod +x .git/hooks/pre-push && echo "pre-push hook installed"
