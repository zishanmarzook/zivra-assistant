from zivra.core.search import search
from zivra.memory.personal import PersonalMemory, Record
from zivra.productivity.tasks import Tasks
from zivra.memory.knowledge import Knowledge


def test_search_consent_scope_and_deletion(tmp_path):
    memory = PersonalMemory(tmp_path)
    memory.enable(True)
    memory.save([Record("Note","Geometry","Geometry revision")])
    assert not search(tmp_path,"geometry","All",False)
    assert search(tmp_path,"geometry","Memory",True)
    memory.enable(False)
    assert not search(tmp_path,"geometry","All",True)
    tasks = Tasks(tmp_path)
    key = tasks.add("Geometry homework")
    assert search(tmp_path,"geometry","All",False)[0].identifier == key
    tasks.remove(key)
    library = Knowledge(tmp_path)
    path = tmp_path/"geometry.md"
    path.write_text("Geometry homework")
    doc = library.import_file(path)
    assert search(tmp_path,"geometry","Knowledge",False)[0].identifier == doc
    library.remove(doc)
    assert not search(tmp_path,"geometry","All",True)
