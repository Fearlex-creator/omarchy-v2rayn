import sys
from pathlib import Path
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
import control
class RoutingTests(unittest.TestCase):
 def test_exact_app_and_domain_precede_vpn(self):
  self.assertEqual(control.routing_rules({'bypass':[{'kind':'app','value':'/usr/lib/chatgpt/ChatGPT'},{'kind':'domain','value':'example.com'}]}),['PROCESS-PATH,/usr/lib/chatgpt/ChatGPT,DIRECT','DOMAIN-SUFFIX,example.com,DIRECT','MATCH,PROXY'])
 def test_reject_rule_injection(self):
  for kind,value in [('app','/bin/x,DIRECT'),('app','/bin/*'),('domain','https://example.com'),('domain','example.com\nMATCH,DIRECT')]:
   with self.assertRaises(control.Failure):control.validate_bypass(kind,value)
 def test_failed_reload_restores_previous_rules(self):
  original={'bypass':[]}
  with patch.object(control,'settings',return_value=original),patch.object(control,'is_active',return_value=True),patch.object(control,'private_json') as write,patch.object(control,'generate'),patch.object(control,'api',side_effect=[control.Failure('reload failed'),{}]):
   with self.assertRaises(control.Failure):control.bypass_change(['add','app','/usr/bin/test'])
   self.assertEqual(write.call_args_list[-1].args[1],{'bypass':[]})
