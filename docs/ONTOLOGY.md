# Fraud domain ontology and RDF graph

The lab can now export its account activity relationships as a standards-based
RDF graph. The graph complements the existing time-windowed network features;
it does not replace the Python rule engine or SQLite event store.

## Standards included

- OWL 2 vocabulary in \`ontology/fraud-ontology.ttl\`: Account, Device, Payee,
  Transaction, Referral and LoginEvent classes, typed properties, inverse
  relationships, property hierarchies and disjoint entity classes.
- SKOS concept scheme in \`ontology/fraud-patterns.skos.ttl\`: controlled labels
  and definitions for account takeover, mule networks, reversal abuse, referral
  farming and new-payee bursts.
- SHACL constraints in \`ontology/fraud-shapes.ttl\`: account, device, payee and
  transaction identifiers, positive transaction amounts, timestamps and
  transaction ownership.
- SPARQL queries in \`ontology/queries.sparql\`: shared-device relationships and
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
