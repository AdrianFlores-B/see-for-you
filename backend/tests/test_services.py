"""Unit tests for the Bedrock helper. The AWS client is replaced with a fake."""

import pytest

import services


class ValidationException(Exception):
    pass


class FakeBedrock:
    """Stands in for boto3's bedrock-runtime client and records every call."""

    class exceptions:
        ValidationException = ValidationException

    def __init__(self, content, refuses_temperature=False):
        self.content = content
        self.refuses_temperature = refuses_temperature
        self.calls = []

    def converse(self, **request):
        self.calls.append(request)
        if self.refuses_temperature and "temperature" in request["inferenceConfig"]:
            raise ValidationException("This model doesn't support the temperature field.")
        return {"output": {"message": {"content": self.content}}}


@pytest.fixture
def use_fake(monkeypatch):
    def install(fake):
        monkeypatch.setattr(services, "_client", lambda service_name, attempts=2: fake)
        monkeypatch.setattr(services, "_NO_TEMPERATURE", set())
        return fake
    return install


def test_asks_with_temperature_zero_and_returns_the_text(use_fake):
    fake = use_fake(FakeBedrock([{"text": "  hola  "}]))
    answer = services._ask_model("some-model", [{"text": "hello"}], max_tokens=50, instructions="Translate.")
    assert answer == "hola"
    assert fake.calls[0]["inferenceConfig"] == {"maxTokens": 50, "temperature": 0}
    assert fake.calls[0]["system"] == [{"text": "Translate."}]


def test_a_model_that_refuses_temperature_is_asked_again_without_it(use_fake):
    fake = use_fake(FakeBedrock([{"text": "ok"}], refuses_temperature=True))
    assert services._ask_model("picky-model", [{"text": "hi"}], max_tokens=50) == "ok"
    assert [call["inferenceConfig"] for call in fake.calls] == [
        {"maxTokens": 50, "temperature": 0},
        {"maxTokens": 50},
    ]
    # The next request remembers it: one call, not two.
    services._ask_model("picky-model", [{"text": "hi"}], max_tokens=50)
    assert len(fake.calls) == 3


def test_other_validation_errors_are_not_hidden(use_fake):
    class Broken(FakeBedrock):
        def converse(self, **request):
            raise ValidationException("The image is too large.")

    use_fake(Broken([]))
    with pytest.raises(ValidationException):
        services._ask_model("some-model", [{"text": "hi"}], max_tokens=50)


def test_reasoning_blocks_are_ignored(use_fake):
    use_fake(FakeBedrock([
        {"reasoningContent": {"reasoningText": {"text": "Let me look at the skin..."}}},
        {"text": '{"kind": "fruit"}'},
    ]))
    assert services._ask_model("thinking-model", [{"text": "hi"}], max_tokens=50) == '{"kind": "fruit"}'


def test_the_fruit_command_uses_its_own_model(use_fake):
    fake = use_fake(FakeBedrock([{"text": "{}"}]))
    services.rate_produce(b"\xff\xd8 fake jpeg")
    assert fake.calls[0]["modelId"] == services.FRUIT_MODEL_ID
    # ...and is told not to "think" first, which makes it four times faster.
    assert fake.calls[0]["additionalModelRequestFields"] == {"reasoning_effort": "none"}


def test_other_models_get_no_special_settings(use_fake):
    fake = use_fake(FakeBedrock([{"text": "ok"}]))
    services._ask_model("some-model", [{"text": "hi"}], max_tokens=50)
    assert "additionalModelRequestFields" not in fake.calls[0]


# ------------------------------------------------------------ backups

def aws_error(code):
    from botocore.exceptions import ClientError
    return ClientError({"Error": {"Code": code, "Message": "test"}}, "Operation")


class FakeAws:
    """One fake for every service; `failing` lists what should break."""

    class exceptions:
        ValidationException = ValidationException

    def __init__(self, failing=()):
        self.failing = set(failing)
        self.calls = []

    def converse(self, **request):
        self.calls.append(("converse", request["modelId"]))
        if request["modelId"] in self.failing:
            raise aws_error("ThrottlingException")
        return {"output": {"message": {"content": [{"text": "answer from " + request["modelId"]}]}}}

    def translate_text(self, **request):
        self.calls.append(("translate", request["TargetLanguageCode"]))
        if "translate" in self.failing:
            raise aws_error("SubscriptionRequiredException")
        return {"TranslatedText": "Esto es una manzana."}

    def synthesize_speech(self, **request):
        self.calls.append(("polly", request["Engine"]))
        if request["Engine"] in self.failing:
            raise aws_error("ValidationException")

        class Stream:
            def read(self):
                return b"MP3 " + request["Engine"].encode()
        return {"AudioStream": Stream()}


def test_when_the_fruit_model_fails_the_backup_model_answers(use_fake):
    fake = use_fake(FakeAws(failing=[services.FRUIT_MODEL_ID]))
    assert services.rate_produce(b"\xff\xd8 jpeg") == "answer from " + services.BEDROCK_MODEL_ID
    assert [model for _, model in fake.calls] == [services.FRUIT_MODEL_ID, services.BEDROCK_MODEL_ID]


def test_the_backup_model_can_be_asked_directly(use_fake):
    fake = use_fake(FakeAws())
    services.rate_produce(b"\xff\xd8 jpeg", backup=True)
    assert fake.calls == [("converse", services.BEDROCK_MODEL_ID)]


def test_spanish_comes_from_amazon_translate(use_fake):
    fake = use_fake(FakeAws())
    assert services.translate_to_spanish("This is an apple.") == "Esto es una manzana."
    assert fake.calls == [("translate", "es-MX")]


def test_without_amazon_translate_the_language_model_translates(use_fake):
    fake = use_fake(FakeAws(failing=["translate"]))
    assert services.translate_to_spanish("This is an apple.") == "answer from " + services.BEDROCK_MODEL_ID
    assert fake.calls == [("translate", "es-MX"), ("converse", services.BEDROCK_MODEL_ID)]


def test_the_most_natural_voice_engine_is_tried_first(use_fake):
    fake = use_fake(FakeAws())
    assert services.synthesize_speech("Hola", "es") == b"MP3 generative"
    assert fake.calls == [("polly", "generative")]


def test_without_the_generative_engine_the_neural_voice_speaks(use_fake):
    fake = use_fake(FakeAws(failing=["generative"]))
    assert services.synthesize_speech("Hola", "es") == b"MP3 neural"
    assert fake.calls == [("polly", "generative"), ("polly", "neural")]
