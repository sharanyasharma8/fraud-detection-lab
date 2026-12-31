"""RDF/OWL knowledge graph utilities for the synthetic fraud domain."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import quote

ASSET_DIR = Path(__file__).resolve().parents[1] / "ontology"
BASE_IRI = "https://w3id.org/fraudlab/ontology#"


def _dependencies():
    try:
        from rdflib import Graph, Literal, Namespace, URIRef
        from rdflib.namespace import RDF, XSD
        from pyshacl import validate
        from owlrl import DeductiveClosure, OWLRL_Semantics
    except ImportError as exc:
        raise RuntimeError(
            "Install the semantic extra with python -m pip install -e '.[semantic]'."
        ) from exc
    return Graph, Literal, Namespace, URIRef, RDF, XSD, validate, DeductiveClosure, OWLRL_Semantics


def _local_id(value: Any) -> str:
    return quote(str(value), safe="._-")


def load_assets():
    Graph, *_ = _dependencies()
    ontology = Graph().parse(ASSET_DIR / "fraud-ontology.ttl", format="turtle")
    shapes = Graph().parse(ASSET_DIR / "fraud-shapes.ttl", format="turtle")
    vocabulary = Graph().parse(ASSET_DIR / "fraud-patterns.skos.ttl", format="turtle")
    return ontology, shapes, vocabulary


def build_knowledge_graph(data: dict[str, Any]):
    """Build a labelled-data-free graph from operational event tables."""
    Graph, Literal, Namespace, _, RDF, XSD, *_ = _dependencies()
    ontology, _, vocabulary = load_assets()
    graph = Graph()
    graph.bind("fraud", Namespace(BASE_IRI))
    graph.bind("rdf", RDF)
    graph.bind("xsd", XSD)
    for source in (ontology, vocabulary):
        for triple in source:
            graph.add(triple)

    fraud = Namespace(BASE_IRI)
    accounts: set[int] = set()

    for row in data.get("users", []):
        accounts.add(int(row["user_id"]))
    for row in data.get("auth_events", []):
        accounts.add(int(row["user_id"]))
    for row in data.get("transactions", []):
        accounts.add(int(row["user_id"]))
        if row.get("counterparty_user_id") is not None:
            accounts.add(int(row["counterparty_user_id"]))
    for row in data.get("referrals", []):
        accounts.add(int(row["referrer_user_id"]))
        accounts.add(int(row["referred_user_id"]))

    account_nodes = {}
    for user_id in sorted(accounts):
        node = fraud[f"account/{user_id}"]
        account_nodes[user_id] = node
        graph.add((node, RDF.type, fraud.Account))
        graph.add((node, fraud.accountId, Literal(str(user_id), datatype=XSD.string)))

    device_nodes = {}

    def get_device(device_id):
        key = str(device_id)
        if key not in device_nodes:
            node = fraud[f"device/{_local_id(key)}"]
            device_nodes[key] = node
            graph.add((node, RDF.type, fraud.Device))
            graph.add((node, fraud.deviceId, Literal(key, datatype=XSD.string)))
        return device_nodes[key]

    payee_nodes = {}

    def get_payee(user_id, payee_key):
        key = (int(user_id), str(payee_key))
        if key not in payee_nodes:
            node = fraud[f"payee/{key[0]}/{_local_id(key[1])}"]
            payee_nodes[key] = node
            graph.add((node, RDF.type, fraud.Payee))
            graph.add((node, fraud.payeeKey, Literal(key[1], datatype=XSD.string)))
        return payee_nodes[key]

    for index, row in enumerate(data.get("auth_events", [])):
        user = account_nodes[int(row["user_id"])]
        device_id = row.get("device_id")
        if device_id:
            device = get_device(device_id)
            if row["event_type"] == "login_ok":
                graph.add((user, fraud.usesDevice, device))
        event = fraud[f"login-event/{row['user_id']}/{row['ts']}/{index}"]
        graph.add((event, RDF.type, fraud.LoginEvent))
        graph.add((event, fraud.actorAccount, user))
        graph.add((event, fraud.occurredAt, Literal(int(row["ts"]), datatype=XSD.integer)))
        graph.add((event, fraud.eventType, Literal(str(row["event_type"]), datatype=XSD.string)))

    for row in data.get("beneficiaries", []):
        user_id = int(row["user_id"])
        payee = get_payee(user_id, row["payee_key"])
        graph.add((account_nodes[user_id], fraud.addedPayee, payee))

    for row in data.get("transactions", []):
        txn = fraud[f"transaction/{_local_id(row['txn_id'])}"]
        sender_id = int(row["user_id"])
        sender = account_nodes[sender_id]
        graph.add((txn, RDF.type, fraud.Transaction))
        graph.add((txn, fraud.transactionId, Literal(str(row["txn_id"]), datatype=XSD.string)))
        graph.add((txn, fraud.amount, Literal(Decimal(str(row["amount"])), datatype=XSD.decimal)))
        graph.add((txn, fraud.occurredAt, Literal(int(row["ts"]), datatype=XSD.integer)))
        graph.add((txn, fraud.transactionType, Literal(str(row["txn_type"]), datatype=XSD.string)))
        graph.add((txn, fraud.initiatedBy, sender))
        device_id = row.get("device_id")
        if device_id:
            device = get_device(device_id)
            graph.add((txn, fraud.usesDeviceInTransaction, device))
            graph.add((sender, fraud.usesDevice, device))
        payee_key = row.get("payee_key")
        if payee_key:
            payee = get_payee(sender_id, payee_key)
            graph.add((txn, fraud.involvesPayee, payee))
        recipient_id = row.get("counterparty_user_id")
        if recipient_id is not None:
            recipient = account_nodes[int(recipient_id)]
            graph.add((txn, fraud.transfersToAccount, recipient))
            if row["txn_type"] in {"pay", "upi_transfer", "bill_pay"}:
                graph.add((sender, fraud.transfersTo, recipient))

    for row in data.get("referrals", []):
        referral = fraud[f"referral/{_local_id(row['referral_id'])}"]
        graph.add((referral, RDF.type, fraud.Referral))
        graph.add((referral, fraud.referrer, account_nodes[int(row["referrer_user_id"]) ]))
        graph.add((referral, fraud.referredAccount, account_nodes[int(row["referred_user_id"]) ]))
        graph.add((referral, fraud.occurredAt, Literal(int(row["ts"]), datatype=XSD.integer)))

    # Labels are deliberately excluded to keep evaluation ground truth outside the graph.
    return graph


def validate_knowledge_graph(graph):
    _, _, _, _, _, _, validate, *_ = _dependencies()
    ontology, shapes, _ = load_assets()
    conforms, report_graph, report_text = validate(
        data_graph=graph,
        shacl_graph=shapes,
        ont_graph=ontology,
        inference="owlrl",
        abort_on_first=False,
        allow_warnings=False,
        meta_shacl=True,
    )
    return bool(conforms), report_graph, report_text


def infer_knowledge_graph(graph):
    *_, DeductiveClosure, OWLRL_Semantics = _dependencies()
    inferred = graph.__class__()
    for prefix, namespace in graph.namespaces():
        inferred.bind(prefix, namespace)
    for triple in graph:
        inferred.add(triple)
    DeductiveClosure(OWLRL_Semantics).expand(inferred)
    return inferred


def run_sparql(graph, query: str):
    return list(graph.query(query))


def semantic_report(graph, *, include_inference: bool = False):
    _, _, Namespace, _, RDF, _, *_ = _dependencies()
    fraud = Namespace(BASE_IRI)
    conforms, _, report_text = validate_knowledge_graph(graph)
    query = (ASSET_DIR / "queries.sparql").read_text(encoding="utf-8")
    first_query, second_query = query.split("\n\n# Multi-hop transfer paths.", 1)
    shared_query = first_query[first_query.index("PREFIX"):]
    transfer_query = "PREFIX" + second_query.split("PREFIX", 1)[1]
    shared = run_sparql(graph, shared_query)
    transfer_paths = run_sparql(graph, transfer_query)
    result = {
        "conforms": conforms,
        "validation_report": report_text,
        "triple_count": len(graph),
        "account_count": len(set(graph.subjects(RDF.type, fraud.Account))),
        "transaction_count": len(set(graph.subjects(RDF.type, fraud.Transaction))),
        "shared_device_account_pairs": len(shared),
        "multi_hop_transfer_pairs": len(transfer_paths),
    }
    if include_inference:
        inferred = infer_knowledge_graph(graph)
        result["inferred_triple_count"] = len(inferred)
        result["inferred_used_by_account_edges"] = len(
            list(inferred.triples((None, fraud.usedByAccount, None)))
        )
    return result


def export_knowledge_graph(graph, path: str | Path) -> Path:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    graph.serialize(destination=str(output), format="turtle")
    return output


def build_and_report(data: dict[str, Any], output_path: str | Path, *, include_inference: bool = False):
    graph = build_knowledge_graph(data)
    report = semantic_report(graph, include_inference=include_inference)
    if not report["conforms"]:
        raise ValueError(f"SHACL validation failed:\n{report['validation_report']}")
    export_knowledge_graph(graph, output_path)
    return report
