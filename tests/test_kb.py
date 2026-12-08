from app.services.kb_service import list_pages, split_page

PAGE = """# Fees

Intro to fees.

## Refunds

Refunds take 5 days.

```
# not a heading
```

## Empty

# Limits

Daily limit is 500.
"""


def test_split_page_by_heading_with_trail():
    sections = split_page("fees.md", PAGE)
    assert [(s.heading, s.text.splitlines()[0]) for s in sections] == [
        ("Fees", "Intro to fees."),
        ("Fees > Refunds", "Refunds take 5 days."),
        ("Limits", "Daily limit is 500."),
    ]
    assert "# not a heading" in sections[1].text
    assert sections[1].content.startswith("Fees > Refunds\nRefunds take 5 days.")


def test_list_pages_skips_hidden_folders(tmp_path):
    (tmp_path / "guide").mkdir()
    (tmp_path / "guide" / "cards.md").write_text("# Cards\n\nOrder a card.", encoding="utf-8")
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github" / "notes.md").write_text("# Hidden\n\nSkip me.", encoding="utf-8")

    assert list(list_pages(tmp_path)) == ["guide/cards.md"]


def test_exact_word_finds_the_section_that_meaning_alone_does_not(env, reindex):
    client, llm, settings = env
    # To the fake embedding model these four sections and the question all look the same.
    (settings.kb_root / "codes.md").write_text(
        "# Shipping\n\nParcels leave on Monday.\n\n# Codes\n\nE0382 means the value was moved.\n\n"
        "# Hours\n\nThe office opens at nine.\n\n# Colours\n\nThe logo is orange.\n",
        encoding="utf-8",
    )
    reindex()
    conversation_id = client.post("/v1/conversations").json()["id"]

    client.post(f"/v1/conversations/{conversation_id}/messages", json={"message": "What is e0382?"})

    assert "E0382 means the value was moved." in llm.chats[0][1][0]["content"]


def test_word_search_stays_inside_the_users_tags(env, as_user, reindex):
    client, llm, settings = env
    user = as_user("u@example.com")
    secret = client.post("/v1/tags", json={"name": "secret"}).json()["id"]
    (settings.kb_root / "codes.md").write_text("# Codes\n\nE0382 means the value was moved.\n", encoding="utf-8")
    reindex()
    client.put("/v1/files/codes.md", json={"tags": [secret]})
    conversation_id = client.post("/v1/conversations", headers=user).json()["id"]

    client.post(f"/v1/conversations/{conversation_id}/messages", json={"message": "What is e0382?"}, headers=user)

    assert "E0382" not in llm.chats[0][1][0]["content"]
