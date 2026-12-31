# Fraud domain ontology and RDF graph

The lab can now export its account activity relationships as a standards-based
RDF graph. The graph complements the existing time-windowed network features;
it does not replace the Python rule engine or SQLite event store.

## Standards included

- OWL 2 vocabulary in \`fraudlab/ontology/fraud-ontology.ttl\`: Account, Device, Payee,
  Transaction, Referral and LoginEvent classes, typed properties, inverse
  relationships, property hierarchies and disjoint entity classes.
- SKOS concept scheme in \`fraudlab/ontology/fraud-patterns.skos.ttl\`: controlled labels
  and definitions for account takeover, mule networks, reversal abuse, referral
  farming and new-payee bursts.
- SHACL constraints in \`fraudlab/ontology/fraud-shapes.ttl\`: account, device, payee and
  transaction identifiers, positive transaction amounts, timestamps and
  transaction ownership.
- SPARQL queries in \`fraudlab/ontology/queries.sparql\`: shared-device relationships and
  multi-hop account transfer paths.
- OWL 2 RL inference through \`owlrl\` and RDF serialization/query execution
  through RDFLib.

## Build the graph

Install the optional dependency set:

\`\`\`bash
python -m pip install -e ".[semantic]"
\`\`\`

Build a graph from the deterministic synthetic event data:

\`\`\`bash
python -m fraudlab.cli ontology \\
  --seed 19 \\
  --users 500 \\
  --output reports/fraud_knowledge_graph.ttl \\
  --infer
\`\`\`

Use \`--evolving-mules\` to include the evolving mule-ring scenario. The command
validates the generated graph with SHACL before writing Turtle. A validation
failure returns a non-zero exit status and does not produce a successful
validation report.

The report includes the number of accounts and transactions, graph triples,
shared-device pairs, multi-hop transfer pairs and, when \`--infer\` is enabled,
the number of inferred triples and inverse-device relationships.

## Relational-to-RDF mapping

The exporter maps the existing SQLite event tables into ontology entities:

| Source table / column | RDF entity or property |
|---|---|
| users.user_id | fraud:Account / fraud:accountId |
| auth_events.user_id, device_id | fraud:LoginEvent / fraud:actorAccount / fraud:usesDevice |
| beneficiaries.user_id, payee_key | fraud:addedPayee / fraud:Payee |
| transactions.txn_id, amount, ts, txn_type | fraud:Transaction / fraud:transactionId / fraud:amount / fraud:occurredAt / fraud:transactionType |
| transactions.user_id | fraud:initiatedBy |
| transactions.counterparty_user_id | fraud:transfersToAccount / fraud:transfersTo |
| referrals.referrer_user_id, referred_user_id | fraud:Referral / fraud:referrer / fraud:referredAccount |

The mapping is implemented in `fraudlab/ontology.py`; the table above is its
human-readable contract. Login events use `fraud:actorAccount` so OWL domain
inference does not classify them as financial transactions.

## Data boundaries

The graph is built only from operational-style synthetic entities and events:
users, successful/failed authentication events, beneficiaries, transactions
and referrals. The evaluation-only \`labels\` table is deliberately excluded.
The graph therefore cannot read the injected scenario labels used to calculate
held-out precision and recall.

The graph is a historical event graph for the supplied synthetic dataset.
SPARQL path results do not automatically imply fraud. Existing rule logic still
applies its 30-minute window, pass-through conditions, thresholds, legitimate
alternatives and customer-friction measurements. The example graph query is
for relationship discovery; it is not a replacement for the time-aware
feature calculation.

## Validation and CI

\`tests/test_ontology.py\` checks RDF typing, label isolation, SHACL acceptance
and rejection, OWL inverse-property inference, and SPARQL relationship queries.
The repository CI installs the optional semantic dependencies, runs the
ontology export against a deterministic dataset, and uploads the generated
Turtle file as a workflow artifact.

## Scope limits

This is a compact domain ontology designed for this synthetic lab. It is not a
financial industry standard ontology, a production fraud taxonomy, a
certification of compliance, or evidence that any linked account is
fraudulent. The current OWL 2 RL reasoning is forward-chaining over the
exported graph; it does not implement probabilistic reasoning or temporal
reasoning. More complex rule logic remains in the existing event-window
feature and policy pipeline.
