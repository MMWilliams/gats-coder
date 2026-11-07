# Local Ledger browser lab contract

Local-only Python stdlib HTTP + SQLite backend; buildless HTML/CSS/JS frontend.
Server at http://127.0.0.1:8877. Files owned separately: backend server.py and
scenarios.py; frontend static/index.html, static/app.js, static/style.css;
root owns runner.py and verification/integration. No external assets/services.

GET / serves operator dashboard; GET /arena serves randomized task UI, same
frontend entry. Refresh generates a fresh 32-bit layout seed, preserving task
data. ?seed=N replays a presentation. Each render uses randomized DOM ids and
field order, but correct accessible labels and types. Task reset only via
explicit New round. Do not advertise millions of distinct websites as tested.

API JSON envelope: successful endpoints return direct JSON; errors return
{error:string} with non-2xx. Cookie session for synthetic arena login only.

GET /api/state -> {round:{id,kind,title,brief},credentials:{username,password},
authenticated:boolean,profile:{name},threads:[{id,name,handle,messages:[{id,
sender,text,at}]}],catalog:[{id,name,category,price,stock,location}],
requests:[{id,contact_id,customer,email,item_id,quantity,priority,due_date,
address,notes,status}],appointments:[{id,contact_id,title,date,time,notes}],
contacts:[{id,name,handle,email,address}],form_options:{priorities:[...],
statuses:[...]}}. Unauthorized state includes round/credentials/profile only;
thread/contact/catalog/requests/appointments arrays empty until logged in.

POST /api/login {username,password}; /api/logout {}.
POST /api/chat {thread_id,text} -> saved message. Only synthetic local threads.
POST /api/requests {contact_id,customer,email,item_id,quantity,priority,due_date,
address,notes,status}; optional id updates existing request. Validate required
fields, positive quantity/stock, dates, priority enum. Return saved record.
POST /api/appointments {contact_id,title,date,time,notes}; validate slot etc.
GET /api/events -> {events:[{id,kind,at,detail}]} for operator dashboard.
GET /api/metrics -> aggregate rounds, pass/fail, current worker status.
POST /api/round {kind?:intake|lookup|correction|appointment|routing|memory,
seed?:integer} -> new round. Backend cycles kinds if omitted.
GET /api/grade -> {round_id,passed,checks:[{name,passed,detail}]} independent
server checks against private expectations; never returns expected answers.
Only operator/supervisor uses grade/round/events/metrics. Arena has no links to
them and runner does not expose HTTP/evaluate/filesystem tools to its model.

POST /api/training/start {rounds:integer (0=continuous),model?:string} starts
root runner.py in hidden subprocess; /api/training/stop requests stop through
data-dir/stop-training sentinel. Singleton worker; log to local file. Runner
writes data-dir/training-status.json atomically (status, round, step, last_action,
model, completed, passed, last_error). Dashboard polls it through /api/metrics.
Backend may leave start route clearly unavailable until runner.py exists.

Data path default ~/.ledger/browser-lab. Persistent SQLite lab.sqlite3 stores
rounds, synthetic chats and submitted records, events and grades. Runner owns
memory.sqlite3 with per-contact sourced facts and local run logs. Persistent
conversations survive presentation refresh. New rounds have independent task
state and synthetic identities; stable contact ids may recur for memory tasks.

Frontend task form exact accessible labels: Contact, Customer name, Email,
Item, Quantity, Priority, Due date, Delivery address, Notes, Status, Request ID
(update selector only). Appointment: Contact, Appointment title, Date, Time,
Notes. Chat: named thread button, Message, Send message. Auth: Username,
Password, Sign in. Navigation can vary synonyms but semantic headings remain.
Forms may be multi-step with Next/Back/Submit request and visible confirmation
record ID. Catalog supports search/filter/pagination/details. Chats must show
thread handle to distinguish similar names. Preserve draft on validation error.

Each round must require both UI work and communication, using exact synthetic
source facts from visible chats/records. Examples: intake message->request->
confirmation; lookup stock/location->reply correct thread; update existing
request from later chat correction->confirmation; appointment->reply; similar
names/handles requiring correct recipient; recurring-contact memory retrieval.
Grader checks exact stored fields and correct thread content/IDs, rejects
wrong-recipient responses. Do not silently substitute ground truth into writes.
