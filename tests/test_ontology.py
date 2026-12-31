from decimal import Decimal

from fraudlab.ontology import (
    BASE_IRI,
    build_knowledge_graph,
    infer_knowledge_graph,
    validate_knowledge_graph,
)


def minimal_data():
    return {
        "users": [{"user_id": 1}, {"user_id": 2}, {"user_id": 3}],
        "auth_events": [
            {"ts": 10, "user_id": 1, "device_id": "shared-device", "event_type": "login_ok"},
            {"ts": 11, "user_id": 2, "device_id": "shared-device", "event_type": "login_ok"},
        ],
        "beneficiaries": [{"user_id": 1, "payee_key": "payee-1", "added_ts": 5}],
        "transactions": [
            {
                "txn_id": "transfer-1", "ts": 20, "user_id": 1,
                "txn_type": "upi_transfer", "amount": 10.5, "device_id": "shared-device",
                "payee_key": "payee-1", "counterparty_user_id": 2,
            },
            {
                "txn_id": "transfer-2", "ts": 30, "user_id": 2,
                "txn_type": "upi_transfer", "amount": 4, "device_id": "shared-device",
                "payee_key": None, "counterparty_user_id": 3,
            },
        ],
        "referrals": [
            {"referral_id": "ref-1", "referrer_user_id": 1, "referred_user_id": 3, "ts": 8}
        ],
        "labels": [{"txn_id": "transfer-1", "user_id": 1, "scenario": "mule_network"}],
    }


def test_graph_has_typed_entities_and_excludes_evaluation_labels():
    from rdflib import Namespace
    from rdflib.namespace import RDF

    graph = build_knowledge_graph(minimal_data())
    fraud = Namespace(BASE_IRI)

    assert (fraud["account/1"], RDF.type, fraud.Account) in graph
    assert (fraud["transaction/transfer-1"], RDF.type, fraud.Transaction) in graph
    assert not any("mule_network" in str(term) for triple in graph for term in triple)


def test_shacl_validates_the_generated_graph():
    graph = build_knowledge_graph(minimal_data())
    conforms, _, report = validate_knowledge_graph(graph)

    assert conforms, report


def test_shacl_rejects_a_non_positive_transaction_amount():
    from rdflib import Literal, Namespace
    from rdflib.namespace import XSD

    graph = build_knowledge_graph(minimal_data())
    fraud = Namespace(BASE_IRI)
    txn = fraud["transaction/transfer-1"]
    graph.remove((txn, fraud.amount, None))
    graph.add((txn, fraud.amount, Literal(Decimal("0"), datatype=XSD.decimal)))

    conforms, _, _ = validate_knowledge_graph(graph)

    assert not conforms


def test_login_events_are_not_inferred_as_transactions():
    from rdflib import Namespace
    from rdflib.namespace import RDF

    graph = build_knowledge_graph(minimal_data())
    inferred = infer_knowledge_graph(graph)
    fraud = Namespace(BASE_IRI)

    assert (fraud["login-event/1/10/0"], RDF.type, fraud.LoginEvent) in inferred
    assert (fraud["login-event/1/10/0"], RDF.type, fraud.Transaction) not in inferred


def test_owlrl_infers_inverse_device_relationship():
    from rdflib import Namespace

    graph = build_knowledge_graph(minimal_data())
    inferred = infer_knowledge_graph(graph)
    fraud = Namespace(BASE_IRI)

    assert (fraud["device/shared-device"], fraud.usedByAccount, fraud["account/1"]) in inferred
    assert len(inferred) > len(graph)


def test_sparql_finds_shared_devices_and_multihop_transfer_paths():
    from rdflib import Namespace

    graph = build_knowledge_graph(minimal_data())
    fraud = Namespace(BASE_IRI)
    shared_query = """
        PREFIX fraud: <https://w3id.org/fraudlab/ontology#>
        SELECT ?account ?other WHERE {
          ?account fraud:usesDevice ?device .
          ?other fraud:usesDevice ?device .
          FILTER (?account != ?other)
        }
    """
    chain_query = """
        PREFIX fraud: <https://w3id.org/fraudlab/ontology#>
        SELECT ?source ?destination WHERE {
          ?source fraud:transfersTo+ ?destination .
          FILTER (?source != ?destination)
        }
    """

    shared = list(graph.query(shared_query))
    chains = list(graph.query(chain_query))

    assert any(row.account == fraud["account/1"] and row.other == fraud["account/2"] for row in shared)
    assert any(row.source == fraud["account/1"] and row.destination == fraud["account/3"] for row in chains)
