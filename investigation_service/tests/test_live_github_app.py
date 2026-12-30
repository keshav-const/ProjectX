import unittest
from unittest.mock import patch,Mock
from investigation_service.github_intake import Grant
from investigation_service.live_github_app import verify_registration,verify_delivery,checked,LiveCheckFailure
from investigation_service.github_source import GitHubApiError,GitHubSourcePolicyError

class LiveGateTests(unittest.TestCase):
    def setUp(self):
        self.grant=Grant(12,34,"owner/repo","alice")
        self.permissions={key:"read" for key in ["contents","issues","pull_requests","metadata"]}
        self.app={"id":42,"permissions":self.permissions,"events":["issues","pull_request"]}
        self.install={"id":12,"app_id":42,"repository_selection":"selected","suspended_at":None,
                      "account":{"login":"owner"},"permissions":self.permissions}
        self.source=Mock()
    @patch("investigation_service.live_github_app.app_assertion",return_value="synthetic")
    def test_registration_confirmation_and_broad_install_refused(self,_):
        self.source._request.side_effect=[self.app,self.install]
        self.assertEqual(verify_registration(self.source,self.grant),42)
        # Source-only acceptance can run before the public webhook is hosted.
        self.source._request.side_effect=[{**self.app,"events":[]},self.install]
        self.assertEqual(verify_registration(self.source,self.grant),42)
        self.source._request.side_effect=[{**self.app,"events":[]},self.install]
        with self.assertRaises(ValueError):verify_registration(self.source,self.grant,require_events=True)
        self.source._request.side_effect=[self.app,{**self.install,"repository_selection":"all"}]
        with self.assertRaises(ValueError):verify_registration(self.source,self.grant)
        self.source._request.side_effect=[self.app,{**self.install,"permissions":{**self.permissions,"issues":"write"}}]
        with self.assertRaises(ValueError):verify_registration(self.source,self.grant)
    @patch("investigation_service.live_github_app.app_assertion",return_value="synthetic")
    def test_actual_delivery_metadata_gate(self,_):
        url="https://example.test/api/github/webhook"
        config={"url":url,"content_type":"json","insecure_ssl":"0"}
        delivery={"id":51,"installation_id":12,"repository_id":34,"event":"pull_request",
                  "action":"opened","status_code":202,"response":{"payload":'{"detail":"Delivery received."}'}}
        self.source._request.side_effect=[config,delivery]
        self.assertEqual(verify_delivery(self.source,self.grant,51,url),51)
        self.source._request.side_effect=[config,{**delivery,"repository_id":35}]
        with self.assertRaises(ValueError):verify_delivery(self.source,self.grant,51,url)
        self.source._request.side_effect=[config,{**delivery,"response":{"payload":"wrong"}}]
        with self.assertRaises(ValueError):verify_delivery(self.source,self.grant,51,url)
        with self.assertRaises(ValueError):verify_delivery(self.source,self.grant,51,"http://example.test/api/github/webhook")


    def test_safe_stage_diagnostics(self):
        report=Mock()
        self.assertEqual(checked("stage",lambda:42,report),42)
        report.assert_called_once_with("Live GitHub App stage passed: stage")
        report.reset_mock()
        for error,expected in [(ValueError("sensitive credential"),"Live check failed at stage"),
                               (GitHubApiError(403),"Live check failed at stage (GitHub HTTP 403)"),
                               (GitHubSourcePolicyError("credential_format"),"Live check failed at stage (policy: credential_format)")]:
            with self.subTest(error=type(error).__name__):
                def denied():raise error
                with self.assertRaises(LiveCheckFailure) as failure:
                    checked("stage",denied,report)
                self.assertEqual(str(failure.exception),expected)
                self.assertNotIn("sensitive credential",str(failure.exception))
                report.assert_not_called()
