// Decks <-> Google Tasks bridge. Needs the "Tasks API" service (Services > + > Tasks API).
const KEY = "CHANGE_ME_TO_A_LONG_RANDOM_STRING"; // must match "key" in /opt/taskboard/google.json on the Pi

function doGet(e) {
  const p = e.parameter;
  const out = o => ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON);
  if (p.key !== KEY) return out({ error: "unauthorized" });
  try {
    const L = Tasks.Tasklists.list().items[0].id;
    if (p.a === "list") {
      let items = [], t;
      do {
        const r = Tasks.Tasks.list(L, { showCompleted: true, showHidden: true, maxResults: 100, pageToken: t });
        items = items.concat(r.items || []);
        t = r.nextPageToken;
      } while (t);
      return out(items.map(x => ({ id: x.id, title: x.title, due: x.due, status: x.status })));
    }
    if (p.a === "add") return out({ id: Tasks.Tasks.insert({ title: p.title, due: p.due + "T00:00:00.000Z" }, L).id });
    if (p.a === "done") {
      Tasks.Tasks.patch(p.v === "1" ? { status: "completed" } : { status: "needsAction", completed: null }, L, p.id);
      return out({});
    }
    if (p.a === "del") { Tasks.Tasks.remove(L, p.id); return out({}); }
  } catch (err) { return out({ error: String(err) }); }
  return out({ error: "bad action" });
}
