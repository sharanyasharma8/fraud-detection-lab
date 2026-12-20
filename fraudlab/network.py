from collections import defaultdict, deque

SPEND_TYPES = {"pay", "upi_transfer", "bill_pay"}


def _user(user_id):
    return f"user:{user_id}"


def build_network_features(data, window_seconds=1800):
    events = []

    for row in data["auth_events"]:
        if row["event_type"] == "login_ok" and row["device_id"]:
            events.append((
                row["ts"], _user(row["user_id"]),
                f"device:{row['device_id']}", "device",
            ))

    for row in data["transactions"]:
        if row["txn_type"] not in SPEND_TYPES:
            continue
        if row["counterparty_user_id"] is not None:
            events.append((
                row["ts"], _user(row["user_id"]),
                _user(row["counterparty_user_id"]), "transfer",
            ))
        if row["payee_key"]:
            events.append((
                row["ts"], _user(row["user_id"]),
                f"payee:{row['payee_key']}", "payee",
            ))

    for row in data["referrals"]:
        events.append((
            row["ts"], _user(row["referrer_user_id"]),
            _user(row["referred_user_id"]), "referral",
        ))

    events.sort(key=lambda row: row[0])
    transactions = sorted(
        data["transactions"], key=lambda row: (row["ts"], row["txn_id"])
    )

    adjacency = defaultdict(set)
    edge_counts = defaultdict(int)
    active_edges = deque()
    event_index = 0
    results = {}

    for tx in transactions:
        ts = tx["ts"]

        while event_index < len(events) and events[event_index][0] < ts:
            event_ts, left, right, kind = events[event_index]
            event_index += 1
            if left == right:
                continue
            pair = tuple(sorted((left, right)))
            edge_counts[pair] += 1
            adjacency[left].add(right)
            adjacency[right].add(left)
            active_edges.append((event_ts, left, right, kind, pair))

        while active_edges and active_edges[0][0] < ts - window_seconds:
            _, left, right, _, pair = active_edges.popleft()
            edge_counts[pair] -= 1
            if edge_counts[pair] == 0:
                del edge_counts[pair]
                adjacency[left].discard(right)
                adjacency[right].discard(left)

        start = _user(tx["user_id"])
        seen = {start}
        stack = [start]

        while stack:
            node = stack.pop()
            for neighbor in adjacency[node]:
                if neighbor not in seen:
                    seen.add(neighbor)
                    stack.append(neighbor)

        transfer_links = len({
            pair
            for _, left, right, kind, pair in active_edges
            if kind == "transfer" and left in seen and right in seen
        })
        link_types = {
            kind
            for _, left, right, kind, _ in active_edges
            if left in seen and right in seen
        }

        results[tx["txn_id"]] = {
            "network_component_size": sum(
                node.startswith("user:") for node in seen
            ),
            "network_transfer_links_30m": transfer_links,
            "network_link_types": len(link_types),
        }

    return results
