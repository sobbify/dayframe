import os, tempfile, unittest
os.environ["DAYFRAME_HOME"] = tempfile.mkdtemp()
from dayframe import clock, db, memory, tasks, tools
db.migrate()

class Core(unittest.TestCase):
    def test_parse(self):
        due, title = clock.parse("tomorrow at 5 PM to check the build")
        self.assertIn("T17:00", due); self.assertEqual(title, "to check the build")
        with self.assertRaises(ValueError): clock.parse("tomorrow at 5 to check")
    def test_memory(self):
        memory.save("Filmforge is my camera project")
        self.assertTrue(memory.search("filmforge"))
        self.assertEqual(tools.save_memory("guess")["confirmed"], 0)
    def test_recurrence(self):
        t = tasks.create("x", due_at="2030-01-31T10:00", recurrence_rule="monthly")
        tasks.complete(t["id"])
        self.assertTrue(tasks.list_()[0]["due_at"].startswith("2030-02-28"))
    def test_delete_needs_confirm(self):
        self.assertFalse(tools.call("delete_task", {"id": 1})["success"])

unittest.main()
