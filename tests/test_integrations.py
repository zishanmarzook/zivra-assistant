from zivra.integrations.catalog import INTEGRATIONS, availability
from zivra.core.commands import classify


def test_catalog_bindings_only_target_real_operations():
    for binding in INTEGRATIONS:
        assert bool(binding.page) != bool(binding.command)
        if binding.command:
            assert classify(binding.command).action == "launch"
            assert "unconnected" in availability(binding, windows=True, launcher=True)
            assert "disabled" in availability(binding, windows=True, launcher=False)
        else:
            assert binding.page in {"Knowledge", "Tasks"}
