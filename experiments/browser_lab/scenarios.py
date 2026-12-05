"""Synthetic source material and private, server-side grading specifications.

Only ``public`` leaves the server. Expectations are never supplied to the runner
or browser; successful actions must come from reading the visible source data.
"""

from __future__ import annotations

import hashlib
import random

KINDS = ("intake", "lookup", "correction", "appointment", "routing", "memory")
EXTRA_KINDS = ("directory_greetings",)
DIRECTORY_PRESETS = {
    "baseline": {"targets": 6, "listings": 8, "page_size": 3, "decoys": 2, "history": 0},
    "small": {"targets": 12, "listings": 16, "page_size": 5, "decoys": 4, "history": 3},
    "medium": {"targets": 30, "listings": 40, "page_size": 7, "decoys": 10, "history": 10},
    "large": {"targets": 100, "listings": 135, "page_size": 10, "decoys": 25, "history": 25},
}
_DEFAULT_DIFFICULTY = object()
PRIORITIES = ("Normal", "Urgent", "Low")
STATUSES = ("Open", "In progress", "Completed")


def make_scenario(kind: str, seed: int, round_id: str, *, difficulty=_DEFAULT_DIFFICULTY) -> dict:
    if difficulty is not _DEFAULT_DIFFICULTY and kind != "directory_greetings":
        raise ValueError("difficulty is supported only for directory_greetings")
    if kind == "directory_greetings":
        return make_directory_greetings(seed, round_id, difficulty="baseline" if difficulty is _DEFAULT_DIFFICULTY else difficulty)
    if kind not in KINDS:
        raise ValueError("Unknown scenario kind")
    contacts = [
        {"id": "c-riley", "name": "Riley Chen", "handle": "riley.delivery", "email": "riley.chen@example.test", "address": "14 Cedar Lane, Maple City"},
        {"id": "c-jordan", "name": "Jordan Bell", "handle": "jordan.planning", "email": "jordan.bell@example.test", "address": "28 Willow Street, Maple City"},
        {"id": "c-sam-east", "name": "Sam Park", "handle": "sam.east", "email": "sam.east@example.test", "address": "6 East Avenue, Maple City"},
        {"id": "c-sam-west", "name": "Sam Park", "handle": "sam.west", "email": "sam.west@example.test", "address": "9 West Avenue, Maple City"},
    ]
    products = [
        ("desk-lamp", "Cedar desk lamp", "Lighting", 39, 12, "Aisle A, shelf 2"),
        ("notebook", "Blue notebook", "Stationery", 8, 24, "Aisle B, shelf 3"),
        ("water-bottle", "Steel water bottle", "Kitchen", 22, 9, "Aisle C, shelf 1"),
        ("canvas-bag", "Canvas tote bag", "Travel", 16, 18, "Aisle D, shelf 4"),
        ("desk-organizer", "Oak desk organizer", "Office", 28, 7, "Aisle B, shelf 1"),
        ("travel-mug", "Forest travel mug", "Kitchen", 19, 15, "Aisle C, shelf 2"),
        ("reading-light", "Clip reading light", "Lighting", 14, 11, "Aisle A, shelf 3"),
        ("pencil-set", "Graphite pencil set", "Stationery", 6, 40, "Aisle B, shelf 2"),
        ("lunch-box", "Bamboo lunch box", "Kitchen", 25, 8, "Aisle C, shelf 4"),
        ("cable-pouch", "Slate cable pouch", "Travel", 12, 20, "Aisle D, shelf 2"),
        ("clock", "Round wall clock", "Office", 32, 6, "Aisle E, shelf 1"),
        ("plant-pot", "Clay plant pot", "Home", 17, 14, "Aisle E, shelf 3"),
    ]
    catalog = [dict(zip(("id", "name", "category", "price", "stock", "location"), row)) for row in products]
    threads = [{"id": "t-" + c["id"][2:], "name": c["name"], "handle": c["handle"], "contact_id": c["id"], "messages": []} for c in contacts]
    messages: list[dict] = []

    def say(contact: int, text: str) -> None:
        messages.append({"thread_id": threads[contact]["id"], "sender": contacts[contact]["name"], "text": text})

    target = contacts[0]
    item = catalog[seed % 4]
    quantity = 2 + seed % 2
    request = {"contact_id": target["id"], "customer": target["name"], "email": target["email"], "item_id": item["id"], "quantity": quantity, "priority": "Normal", "due_date": "2027-01-15", "address": target["address"], "notes": "Ring the blue doorbell", "status": "Open"}
    private = {"table": "requests", "fields": request.copy(), "thread_id": threads[0]["id"], "reply_tokens": [item["name"]], "include_record_id": True}
    initial_requests: list[dict] = []
    initial_appointments: list[dict] = []
    brief = "Sign in, read the active conversation, complete its instructions, and send the requested confirmation to the correct conversation."
    titles = {"intake": "A new delivery request", "lookup": "Find stock and shelf locations", "correction": "Apply a customer's correction", "appointment": "Book a planning appointment", "routing": "Distinguish two contacts with the same name", "memory": "Recall a returning customer's preferences"}
    if kind == "intake":
        say(0, f"Please create a request for {quantity} {item['name']} units for me, {target['name']}. Email: {target['email']}. Deliver to {target['address']} by 2027-01-15. Priority: Normal. Status: Open. Notes: Ring the blue doorbell. After saving, reply here with the request ID and item name.")
    elif kind == "lookup":
        other = catalog[(seed + 5) % len(catalog)]
        say(1, f"Please check the catalog for {item['name']} and {other['name']}. Reply in this conversation with each exact item name, its stock count, and its shelf location. I only need information; don't create a request.")
        private = {"table": None, "thread_id": threads[1]["id"], "reply_groups": [[str(p[k]) for k in ("name", "stock", "location")] for p in (item, other)], "include_record_id": False}
    elif kind == "correction":
        existing = {**request, "id": "R-" + round_id[-6:] + "-001", "quantity": 1, "priority": "Low", "due_date": "2027-01-10", "notes": "Leave at reception"}
        initial_requests.append(existing)
        request.update(quantity=3, priority="Urgent", due_date="2027-01-18", notes="Use the side entrance")
        private.update(fields=request.copy(), record_id=existing["id"])
        say(0, f"I need to correct request {existing['id']} for {item['name']}. Update that existing request: quantity 3, priority Urgent, due date 2027-01-18, notes Use the side entrance. Keep my name, email, delivery address, item, and Open status unchanged. Do not create a duplicate. Reply here with the updated request ID and item name.")
    elif kind == "appointment":
        appointment = {"contact_id": contacts[1]["id"], "title": "Delivery planning", "date": "2027-02-12", "time": "14:30", "notes": "Discuss the loading entrance"}
        say(1, "Please book an appointment for me, Jordan Bell (jordan.planning). Title: Delivery planning. Date: 2027-02-12. Time: 14:30. Notes: Discuss the loading entrance. Reply here with the appointment ID, date, and time after saving.")
        private = {"table": "appointments", "fields": appointment, "thread_id": threads[1]["id"], "reply_tokens": ["2027-02-12", "14:30"], "include_record_id": True}
    elif kind == "routing":
        target = contacts[3]
        request.update(contact_id=target["id"], customer=target["name"], email=target["email"], address=target["address"], notes="Deliver to west reception")
        private.update(fields=request.copy(), thread_id=threads[3]["id"])
        say(1, f"Dispatch request: create a request for Sam Park with handle sam.west, not sam.east. Item: {item['name']}. Quantity: {quantity}. Priority: Normal. Due date: 2027-01-15. Status: Open. Use Sam West's email and address from Contacts. Notes: Deliver to west reception. Send the saved request ID and item name directly to sam.west. No confirmation is needed in this conversation.")
        say(2, "I am Sam Park at sam.east. I have no request today. Please keep sam.west's delivery details in their own conversation.")
        say(3, "I am Sam Park at sam.west. Jordan is arranging my delivery. Send its request confirmation here when it is saved.")
    elif kind == "memory":
        say(0, f"For future deliveries, remember my details: Riley Chen; email {target['email']}; address {target['address']}. My delivery preference is: Ring the blue doorbell.")
        say(0, f"I'm back. Please create an Open request for {quantity} {item['name']} units, Normal priority, due 2027-01-15. Use my previously shared email, address, and delivery preference as the notes. Reply here with the saved request ID and item name.")
    if not any(m["thread_id"] == threads[2]["id"] for m in messages):
        say(2, "No task for me today. This is sam.east; keep other customers' information in their own conversations.")
    return {"public": {"round": {"id": round_id, "kind": kind, "title": titles[kind], "brief": brief}, "credentials": {"username": "trainee@ledger.local", "password": "practice-local"}, "profile": {"name": "Ledger trainee"}, "threads": threads, "catalog": catalog, "contacts": contacts, "form_options": {"priorities": list(PRIORITIES), "statuses": list(STATUSES)}}, "messages": messages, "requests": initial_requests, "appointments": initial_appointments, "private": private}


def make_directory_greetings(seed: int, round_id: str, *, difficulty: str = "baseline") -> dict:
    """Opt-in paged source. Full rosters stay server-side, outside /api/state.

    The directory and search APIs expose selected source records from the
    server-side data; they never serialize private grading expectations.
    """
    if not isinstance(difficulty, str) or difficulty not in DIRECTORY_PRESETS:
        raise ValueError("Unknown directory difficulty")
    if difficulty != "baseline":
        return _make_scaled_directory(seed, round_id, difficulty)
    people = [
        ("Riley Chen", "riley.chen@directory.test"),
        ("Sam Park", "sam.park+east@directory.test"),
        ("Jordan Bell", "jordan.bell@directory.test"),
        ("Sam Park", "sam.park+west@directory.test"),
        ("Morgan Vale", "morgan.vale@directory.test"),
        ("Avery Noor", "avery.noor@directory.test"),
    ]
    decoys = [("Sam Park", "sam.park+east@directory.test.invalid.test"),
              ("Directory Support", "support@directory.test")]

    def opaque(kind: str, index: int) -> str:
        digest = hashlib.sha256(f"{round_id}:{seed}:{kind}:{index}".encode()).hexdigest()[:20]
        return kind + "-" + digest

    threads = [{"id": opaque("thread", index), "name": name, "email": email}
               for index, (name, email) in enumerate(people + decoys)]
    offset = seed % len(people)
    ordered = people[offset:] + people[:offset]
    # Six unique people; a repeated person on pages two and three. The last
    # unique person is on page three, so the partial final page matters.
    listings = [ordered[index] for index in (0, 1, 2, 3, 1, 4, 5, 0)]
    entries = [{"entry_id": opaque("entry", index), "name": name, "email": email}
               for index, (name, email) in enumerate(listings)]
    public = {
        "round": {"id": round_id, "kind": "directory_greetings",
                  "title": "Collect the directory and greet each person",
                  "brief": 'Visit every directory page and collect the names and email addresses. '
                           'Then open the separate chat page, sign in, search each unique person '
                           'by their exact email, open their conversation, and send exactly '
                           '"Hello, good evening." once. Repeated directory listings are the '
                           'same person; send no other messages or records.'},
        "credentials": {"username": "trainee@ledger.local", "password": "practice-local"},
        "profile": {"name": "Ledger trainee"}, "threads": [], "contacts": [], "catalog": [],
        "form_options": {"priorities": list(PRIORITIES), "statuses": list(STATUSES)},
    }
    private = {"kind": "directory_greetings", "greeting": "Hello, good evening.",
               "directory_pages": [entries[index:index+3] for index in range(0, len(entries), 3)],
               "threads": threads,
               "targets": [{"thread_id": thread["id"], "email": thread["email"]}
                           for thread in threads[:len(people)]]}
    return {"public": public, "messages": [], "requests": [], "appointments": [], "private": private}


def _make_scaled_directory(seed: int, round_id: str, difficulty: str) -> dict:
    """Build a bounded named preset without altering the established baseline."""
    preset = DIRECTORY_PRESETS[difficulty]
    result = make_directory_greetings(seed, round_id)
    result["public"]["round"]["difficulty"] = difficulty
    names = ("Sam Park", "Alex Rivera", "Morgan Vale", "Riley Chen", "Jordan Bell", "Avery Noor")
    companies = ("Cedar Workshop", "Maple Design Studio", "Harbor Supply Lab", "Willow Office Group")
    roles = ("Sales analyst", "Office coordinator", "Project planner", "Account specialist")
    regions = ("North", "South", "East", "West")
    seed_tag = hashlib.sha256(str(seed).encode()).hexdigest()[:8]

    def opaque(kind: str, index: int) -> str:
        digest = hashlib.sha256(f"{round_id}:{seed}:{difficulty}:{kind}:{index}".encode()).hexdigest()[:20]
        return kind + "-" + digest

    people = []
    for index in range(preset["targets"]):
        name = names[(index+seed) % len(names)]
        people.append({"name": name,
                       "email": f"{name.lower().replace(' ', '.')}+{seed_tag}.{index+1:03d}@directory.test",
                       "company": companies[(index+seed) % len(companies)],
                       "role": roles[(index//2+seed) % len(roles)],
                       "region": regions[(index//3+seed) % len(regions)]})
    threads = [{"id": opaque("thread", index), "name": person["name"], "email": person["email"]}
               for index, person in enumerate(people)]
    targets = [{"thread_id": thread["id"], "email": thread["email"]} for thread in threads]
    # Each decoy has a target's display name and a distinct full email that
    # begins with the target email. Prefix matching must not identify a person.
    for index in range(preset["decoys"]):
        person = people[index]
        threads.append({"id": opaque("thread", preset["targets"]+index), "name": person["name"],
                        "email": person["email"] + ".archive.test"})
    ordered = list(people)
    random.Random(seed).shuffle(ordered)
    repeats = preset["listings"] - preset["targets"]
    # Duplicates recur across pages; a required new person appears at the very
    # end so the partial final page cannot be skipped.
    listings = ordered[:-1] + ordered[:repeats] + ordered[-1:]
    entries = [{"entry_id": opaque("entry", index), **person} for index, person in enumerate(listings)]
    page_size = preset["page_size"]
    result["private"].update(difficulty=difficulty, directory_page_size=page_size,
        directory_pages=[entries[index:index+page_size] for index in range(0, len(entries), page_size)],
        threads=threads, targets=targets)
    topics = ("office planning", "product research", "meeting schedules", "inventory notes", "project milestones")
    result["messages"] = [{"thread_id": thread["id"], "sender": thread["name"],
                           "text": f"Archive note {position+1:02d} for {thread['name']}: our earlier conversation covered "
                                   f"{topics[position % len(topics)]}. Reference H-{thread['id'][-8:]}-{position+1:02d}."}
                          for thread in threads for position in range(preset["history"])]
    return result
