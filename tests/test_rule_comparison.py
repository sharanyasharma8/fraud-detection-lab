from fraudlab.rule_comparison import compare_rule_versions


def test_new_rule_improves_evolving_mule_detection():
    result = compare_rule_versions(seed=19)

    old = result["versions"]["v1"]["evolving_mules"]
    new = result["versions"]["v2"]["evolving_mules"]

    assert result["change_in_v2"] == "COORDINATED_NETWORK"
    assert result["versions"]["v1"]["baseline"]["network_rule_fires"] == 0
    assert old["network_rule_fires"] == 0
    assert new["network_rule_fires"] > 0
    assert new["metrics"]["scenario_recall"]["evolving_mule_network"] > old["metrics"]["scenario_recall"].get("evolving_mule_network", 0)
