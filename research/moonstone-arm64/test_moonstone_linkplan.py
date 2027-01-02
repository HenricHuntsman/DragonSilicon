import unittest
from unittest.mock import patch
from moonstone_linkplan import plan

def row(path,dependencies=(),*,kind="shared_or_pie",status="inspected_program_headers"):
    hints=[{"needed":name,"candidates":list(c),"candidate_count":len(c)} for name,c in dependencies]
    return {"path":path,"container":"file","loader_metadata":{
        "status":status,"elf_type":kind,"needed":[h["needed"] for h in hints],
        "dependency_candidate_hints":hints,"dependency_hints_truncated":False}}

class LinkPlan(unittest.TestCase):
    def test_dependency_first(self):
        result=plan([row("app",[("liba",["liba"])]),row("liba",[("libb",["libb"])]),row("libb")])
        self.assertEqual(result["dependency_first_candidates"],["libb","liba","app"])
        self.assertFalse(result["runtime_verified"])

    def test_missing_propagates(self):
        result=plan([row("app",[("lib",["lib"])]),row("lib",[("missing",[])])])
        self.assertEqual(result["dependency_first_candidates"],[])
        self.assertEqual(result["blocked"]["lib"][0]["reason"],"missing_candidate")
        self.assertEqual(result["blocked"]["app"][0]["reason"],"blocked_dependency")

    def test_ambiguous_and_cycle(self):
        result=plan([row("ambiguous",[("lib",["a","b"])]),row("a",[("b",["b"])]),
                     row("b",[("a",["a"])]),row("consumer",[("a",["a"])]),row("independent")])
        self.assertEqual(result["dependency_first_candidates"],["independent"])
        self.assertEqual(result["blocked"]["ambiguous"][0]["reason"],"ambiguous_candidate")
        self.assertEqual(result["blocked"]["consumer"][0]["reason"],"cycle_or_depends_on_cycle")

    def test_module_and_archive_not_claimed(self):
        archive={"container":"archive","path":"app.apk"}
        result=plan([row("module.ko",kind="relocatable"),archive,row("bad",status="unresolved")])
        self.assertEqual(result["archive_nodes_excluded"],1)
        self.assertEqual(result["dependency_first_candidates"],[])
        self.assertEqual(result["blocked"]["module.ko"][0]["reason"],"relocatable_section_and_module_dependencies_unchecked")

    def test_limits(self):
        with patch("moonstone_linkplan.MAX_NODES",1):
            self.assertEqual(plan([row("a"),row("b")])["status"],"limit_exceeded")
        with patch("moonstone_linkplan.MAX_EDGES",0):
            self.assertEqual(plan([row("a",[("b",["b"])]),row("b")])["status"],"limit_exceeded")

if __name__=="__main__":
    unittest.main()
