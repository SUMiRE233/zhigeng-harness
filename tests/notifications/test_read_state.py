import importlib.util
from pathlib import Path
import subprocess,unittest
ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('subscription_tests',ROOT/'tests/subscriptions/test_publication_follow.py');base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)

class NotificationTests(unittest.TestCase):
    setUp=base.SubscriptionTests.setUp
    tearDown=base.SubscriptionTests.tearDown
    call=base.SubscriptionTests.call
    begin=base.SubscriptionTests.begin
    publish=base.SubscriptionTests.publish
    state=base.SubscriptionTests.state
    revoke=base.SubscriptionTests.revoke
    def test_read_is_persistent_owner_authorized_and_not_adoption(self):
        self.begin();self.publish();result=self.state()['results'][0];before=len(self.adapter.calls)
        self.assertTrue(result['unread'])
        self.assertEqual(self.call('contributor','follow_read',{'result_id':result['result_id']})['status'],'unavailable')
        value=self.call('requester','follow_read',{'result_id':result['result_id']});self.assertEqual(value['status'],'viewed');self.assertEqual(value['meaning'],'not_adopted_or_business_completed')
        self.assertFalse(self.state()['results'][0]['unread']);self.assertEqual(len(self.adapter.calls),before)
        self.roles['requester'].index.db.close();self.roles['requester']=base.WebApp(self.path,team_session='requester',factory=lambda:self.adapter)
        self.assertFalse(self.state()['results'][0]['unread']);self.assertEqual(len(self.adapter.calls),before)
    def test_revoked_notification_cannot_be_marked_read(self):
        self.begin();publication=self.publish();result=self.state()['results'][0];self.revoke(publication['receipt']);before=len(self.adapter.calls)
        self.assertEqual(self.call('requester','follow_read',{'result_id':result['result_id']})['status'],'unavailable');self.assertEqual(self.state()['results'],[]);self.assertEqual(len(self.adapter.calls),before)
    def test_production_team_javascript(self):
        result=subprocess.run(['node','tests/notifications/frontend_team.cjs'],cwd=ROOT,capture_output=True,text=True,encoding='utf8',timeout=20)
        out=ROOT/'.coordination/runtime/T22-js';out.mkdir(exist_ok=True,parents=True);(out/'production-js.log').write_text(result.stdout+result.stderr,encoding='utf8')
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)

if __name__=='__main__':unittest.main()
