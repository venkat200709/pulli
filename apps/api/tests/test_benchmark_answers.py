import json
from pathlib import Path

import pytest

from pulli.benchmark.answers import AnsweredModel, Answers, NotAnswered, question_id
from pulli.benchmark.code import inputs_without_value, ready_to_plan, region_of, terraform_in
from pulli.models.base import Finished, ModelUnavailable, Prompt, PromptTooLong
from pulli.stages.understand import Reading

BUCKET = 'resource "aws_s3_bucket" "logs" {\n  bucket = "logs"\n}\n'
ASKED = Prompt(name="plain", version="1", system="Write Terraform.", user="A bucket")


def model(home: Path, seed: int = 1) -> AnsweredModel:
    return AnsweredModel(Answers(home), "qwen2.5-coder:7b", seed)


def answer(home: Path, **values: object) -> None:
    body = model(home).body(ASKED)
    said = {"id": question_id(body), "model": "qwen2.5-coder:7b", "digest": "abc", "seconds": 2.0, **values}
    (home / "001").mkdir()
    (home / "001" / "answers.jsonl").write_text(json.dumps(said) + "\n")


def test_every_terraform_block_of_an_answer_is_read() -> None:
    said = f'Here:\n```hcl\n{BUCKET}```\nand\n```terraform\nvariable "x" {{}}\n```\n```bash\nterraform apply\n```'
    code = terraform_in(said)
    assert "aws_s3_bucket" in code and 'variable "x"' in code and "apply" not in code


def test_an_answer_without_a_fence_or_a_closing_fence_is_still_read() -> None:
    assert terraform_in(BUCKET) == BUCKET
    assert terraform_in(f"```hcl\n{BUCKET}") == BUCKET
    assert terraform_in("I cannot help with that.") == ""


def test_an_input_without_a_value_gets_a_stand_in() -> None:
    said = (
        'variable "db_password" {\n  type = string\n}\nvariable "size" {\n  type = number\n  default = 5\n}\n' + BUCKET
    )
    code = ready_to_plan(said)
    assert inputs_without_value(said) == ("db_password",)
    assert '"Stand-in-4-an-input"' in code and code.count("default") == 2


def test_a_comment_cannot_switch_a_check_off() -> None:
    assert "skip" not in ready_to_plan(BUCKET.replace("{\n", "{\n  # checkov:skip=CKV_AWS_18:not needed\n", 1))


def test_the_region_is_the_one_the_answer_names() -> None:
    assert region_of('provider "aws" {\n  region = "eu-west-1"\n}') == "eu-west-1"
    assert region_of(BUCKET) is None


async def test_a_question_without_an_answer_is_written_down_once(tmp_path: Path) -> None:
    mine = model(tmp_path)
    for _ in range(2):
        with pytest.raises(NotAnswered):
            await anext(aiter(mine.stream(ASKED)))
    assert mine.answers.write_batch("001-first") == 1
    [line] = (tmp_path / "001-first" / "questions.jsonl").read_text().splitlines()
    assert json.loads(line)["body"]["options"]["seed"] == 1
    again = model(tmp_path)
    with pytest.raises(NotAnswered):
        await anext(aiter(again.stream(ASKED)))
    assert again.answers.write_batch("002-second") == 0


async def test_each_repeat_is_its_own_question(tmp_path: Path) -> None:
    assert question_id(model(tmp_path, 1).body(ASKED)) != question_id(model(tmp_path, 2).body(ASKED))


async def test_a_stored_answer_is_replayed_with_its_numbers(tmp_path: Path) -> None:
    answer(tmp_path, response=BUCKET, done_reason="length", prompt_eval_count=9, eval_count=7)
    mine = model(tmp_path)
    *_, last = [item async for item in mine.stream(ASKED)]
    assert isinstance(last, Finished)
    assert (last.text, last.cut_off, last.prompt_tokens, last.output_tokens) == (BUCKET, True, 9, 7)
    assert len(mine.used) == 1


@pytest.mark.parametrize(
    ("said", "error"),
    [({"refused": "too long"}, PromptTooLong), ({"response": "", "done_reason": "stop"}, ModelUnavailable)],
)
async def test_an_answer_that_never_came_is_not_an_empty_one(
    tmp_path: Path, said: dict[str, object], error: type[Exception]
) -> None:
    answer(tmp_path, **said)
    with pytest.raises(error):
        await anext(aiter(model(tmp_path).stream(ASKED)))


async def test_a_model_that_writes_nothing_readable_has_answered(tmp_path: Path) -> None:
    answer(tmp_path, response="", done_reason="stop", eval_count=61)
    *_, last = [item async for item in model(tmp_path).stream(ASKED)]
    assert isinstance(last, Finished)
    assert (last.text, last.output_tokens) == ("", 61)


def test_a_hosted_model_is_asked_in_its_own_format(tmp_path: Path) -> None:
    mine = AnsweredModel(Answers(tmp_path), "openai/gpt-oss-120b", 3, [("reasoning_effort", "low")], hosted=True)
    body = mine.body(ASKED)
    assert [item["role"] for item in body["messages"]] == ["system", "user"]
    assert (body["seed"], body["max_tokens"], body["reasoning_effort"]) == (3, 3072, "low")
    assert "stream" not in body


def test_a_strict_host_gets_a_schema_without_open_objects(tmp_path: Path) -> None:
    asked = ASKED.model_copy(update={"answer": Reading.model_json_schema()})
    mine = AnsweredModel(Answers(tmp_path), "openai/gpt-oss-120b", 1, hosted=True)
    schema = mine.body(asked)["response_format"]["json_schema"]["schema"]
    objects = [schema, *schema["$defs"].values()]
    assert len(objects) > 1
    assert all(item["additionalProperties"] is False for item in objects if item["type"] == "object")
