source "$FIXTURE_DIR/../../lib.sh"
init_repo
write_doc emptied-agents AGENTS.md
write_doc emptied-claude CLAUDE.md
write_doc emptied-testing docs/agents/testing.md
write_doc emptied-history docs/agents/history.md
commit_all
