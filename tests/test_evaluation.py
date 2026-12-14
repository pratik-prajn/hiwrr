import pytest
from fintech_agent.evaluation import evaluate_case, load_cases
from fintech_agent.schemas import ChatRequest

CASES = load_cases()


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_all_cases(case, agent):
    response = agent.chat(ChatRequest(message=case["message"], customer_id=case["customer_id"]))
    assert evaluate_case(case, response, agent)["passed"]


def test_all_categories_covered():
    categories = {case["category"] for case in CASES}
    assert categories == {"payments", "cards", "identity", "account", "faq", "refusal", "out_of_scope"}
    assert 20 <= len(CASES) <= 50
