"""Ask: answering a person's question about their money (A5 to A9, D37, D64).

- `answer.py`: one question from the gates to the streamed, grounded answer.
- `router.py`, `router_phrases.py`, `routes.py`: questions code answers without the model.
- `agent.py`, `prompts.py`, `tools.py`, `models.py`: the answer model, its rules and tools.
- `holdings.py`: the holdings tool; `help_index.py` and `help/`: Yosan's own help pages.
- `answer_cache.py`, `deadline.py`, `load_shedding.py`: speed and cost limits.
- `grounding.py`, `record.py`, `graders.py`, `judge.py`: checking and grading an answer.
- `chat.py`, `chat_read.py`, `chat_memory.py`: the Ask thread, reading it back, and what
  Yosan remembers of it.
- `advice.py`, `other_accounts.py`: the fixed lines for advice and other people's data.
- `answer_feedback.py`, `answer_tables.py`: thumbs up or down, and the entries table.
- `mcp_server.py`, `mcp_tools.py`, `delegation.py`: the tools over MCP (D11).
"""
