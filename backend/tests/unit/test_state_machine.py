import pytest
from app.domain.states import InvalidTransition, OperationState, assert_transition, can_transition


@pytest.mark.parametrize(
    "current,target",
    [
        ("proposed", "approved"),
        ("approved", "executing"),
        ("executing", "succeeded"),
        ("executing", "unknown_outcome"),
        ("unknown_outcome", "succeeded"),
        ("unknown_outcome", "failed"),
    ],
)
def test_legal_transitions_are_allowed(current, target):
    assert can_transition(current, target)
    assert assert_transition(current, target) == OperationState(target)


@pytest.mark.parametrize(
    "current,target",
    [
        ("proposed", "succeeded"),  # cannot skip approval and execution
        ("approved", "succeeded"),
        ("unknown_outcome", "executing"),  # never blindly retry an unknown outcome
        ("succeeded", "failed"),
        ("failed", "executing"),
        ("rejected", "approved"),
    ],
)
def test_illegal_transitions_are_refused(current, target):
    with pytest.raises(InvalidTransition):
        assert_transition(current, target)


def test_terminal_states_have_no_exits():
    from app.domain.states import TERMINAL_OPERATION_STATES

    assert OperationState.SUCCEEDED in TERMINAL_OPERATION_STATES
    assert OperationState.UNKNOWN_OUTCOME not in TERMINAL_OPERATION_STATES
