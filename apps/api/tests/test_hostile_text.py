import time

import pytest

from pulli import hcl
from pulli.intake import File, named, take_in
from pulli.screen import screen

LONG = 150_000
BUCKET = 'resource "aws_s3_bucket" "logs" {\n}\n'


def inside(body: str) -> str:
    return f'resource "aws_s3_bucket" "more" {{\n{body}\n}}\n'


ENDLESS = {
    "one_word": "a" * LONG,
    "dashes": "-" * LONG,
    "dots": "a." * (LONG // 2),
    "words_with_dashes": "a-" * (LONG // 2),
    "web_tokens": "-eyJabcdefgh" * (LONG // 12),
    "passwords": 'password="' * (LONG // 10),
    "addresses": "a://a:" * (LONG // 6),
    "secret_label": f'variable "{"a" * LONG}" {{\n}}',
    "heredocs": "<<EOF\n" * (LONG // 6),
    "comments": "/*" * (LONG // 2),
    "spaces_in_a_block": inside(f"x = 1{' ' * LONG}y"),
    "spaces_after_a_word": inside(f"provisioner{' ' * LONG}x"),
    "open_strings": inside("x = " + '"${' * (LONG // 3)),
    "nested_strings": inside("x = " + '"${' * 3000 + "1" + '}"' * 3000),
    "nested_brackets": inside("x = " + "[" * 20_000 + "]" * 20_000),
    "open_blocks": "a {\n" * (LONG // 4),
}


@pytest.mark.parametrize("text", ENDLESS.values(), ids=ENDLESS)
def test_text_made_to_waste_time_is_read_quickly(text: str) -> None:
    began = time.monotonic()
    given = take_in([File(name="main.tf", text=BUCKET + text)], True)
    assert named(given).startswith("Submitted code: ")
    screen(given.code)
    assert time.monotonic() - began < 10


@pytest.mark.parametrize("name", ["nested_strings", "nested_brackets"])
def test_code_nested_too_deeply_is_refused(name: str) -> None:
    assert "unreadable" in {item.rule for item in screen(BUCKET + ENDLESS[name])}


def test_ordinary_nesting_is_read_to_the_end() -> None:
    code = 'locals {\n  name = "${join("-", ["${var.a}", "${upper("${var.b}")}"])}"\n}\n' + BUCKET
    assert [block.closed for block in hcl.blocks(code)] == [True, True]
    assert screen(code) == ()
