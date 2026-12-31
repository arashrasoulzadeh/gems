import unittest
from update import normalize, credits, merge, parse_issue, candidate, https
class TestCatalog(unittest.TestCase):
    def sample(self,**attrs):
        return {'title':'Sample','playUrl':'https://example.com/game/','evidenceUrl':'https://github.com/example/game','models':['Claude Opus 4.6'],**attrs}
    def test_url_validation(self):
        for url in ['javascript:alert(1)','http://example.com','https://user:pass@example.com','https://','data:text/html,x']:
            self.assertIsNone(https(url))
    def test_deduplicate_and_manual(self):
        result=merge([self.sample(title='Manual')],[self.sample(title='Automatic',playUrl='https://EXAMPLE.com/game')],[])
        self.assertEqual(len(result),1);self.assertEqual(result[0]['title'],'Manual')
    def test_exclude(self):
        self.assertEqual(merge([self.sample()],[],['https://example.com/game']),[])
    def test_credits(self):
        self.assertEqual(credits('Built with Claude Opus 5.5 in Claude Code')[0][0],'Claude Opus 5.5')
        self.assertEqual(credits('NPCs use Gemini for dialogue'),([],[]))
        self.assertEqual(credits('Built with Codex')[0],['Model unspecified'])
    def test_issue(self):
        import json
        g=parse_issue({'number':1,'title':'[Game] Sample','body':'```json\n'+json.dumps(self.sample(featured=True))+'\n```'})
        self.assertEqual(g['issue'],1);self.assertFalse(g['featured'])
    def test_candidate(self):
        r={'name':'game','id':1,'homepage':'https://example.com/game','description':'An adventure browser game built with Claude Opus 5.5','owner':{'login':'creator'},'html_url':'https://github.com/creator/game','stargazers_count':9}
        self.assertEqual(candidate(r,'# Game',{})['stars'],9)
        self.assertIsNone(candidate({**r,'name':'awesome-games'},'# Game',{}))
        self.assertIsNone(candidate({**r,'description':'A game using AI NPCs'},'# Game',{}))
if __name__=='__main__':unittest.main()
