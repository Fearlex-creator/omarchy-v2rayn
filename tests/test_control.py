import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
import control
import subscriptions

class HeadlessTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.directory=Path(self.tmp.name)
    def tearDown(self): self.tmp.cleanup()
    def test_private_write_is_atomic_and_private(self):
        path=self.directory/'settings.json'
        control.private_json(path,{'secret':'private'})
        self.assertEqual(path.stat().st_mode & 0o777,0o600)
        control.private_json(path,{'secret':'changed'})
        self.assertEqual(json.loads(path.read_text()),{'secret':'changed'})
        self.assertEqual(len(list(self.directory.iterdir())),1)
    def test_auto_group_has_no_direct_fallback(self):
        config=control.core_config({'secret':'x','port':10809,'apiPort':19091,'subscriptions':[{'id':'id','name':'name','url':'https://private'}]})
        auto=config['proxy-groups'][0]
        self.assertEqual(auto['type'],'url-test')
        self.assertEqual(auto['tolerance'],0)
        self.assertEqual(auto['interval'],180)
        self.assertNotIn('DIRECT',auto.get('proxies',[]))
        self.assertFalse(config['allow-lan'])
        self.assertEqual(config['external-controller'],'127.0.0.1:19091')
        self.assertNotIn('url',config['proxy-providers']['id'])
    def test_tun_captures_both_ip_families_and_dns(self):
        c=control.core_config({'secret':'x','port':10809,'apiPort':19091,'subscriptions':[]})
        self.assertTrue(c['tun']['enable'])
        self.assertTrue(c['tun']['auto-route'])
        self.assertTrue(c['tun']['strict-route'])
        self.assertTrue(c['ipv6'])
        self.assertTrue(c['tun']['inet6-address'])
        self.assertEqual(c['tun']['dns-hijack'],['any:53','tcp://any:53'])
        self.assertTrue(all(n.endswith('#PROXY') for n in c['dns']['nameserver']))
        self.assertEqual(c['rules'],['MATCH,PROXY'])
    def test_tun_service_has_only_network_capabilities(self):
        import setup_tun
        from types import SimpleNamespace
        account=SimpleNamespace(pw_name='testuser',pw_gid=1000)
        unit=setup_tun.unit_text(account,Path('/home/testuser/core'))
        self.assertIn('User=testuser',unit)
        self.assertIn('CapabilityBoundingSet=CAP_NET_ADMIN CAP_NET_RAW',unit)
        self.assertIn('NoNewPrivileges=yes',unit)
        self.assertIn('SKIP_SYSTEM_IPV6_CHECK=1',unit)
        rule=setup_tun.rule_text('testuser')
        self.assertIn('action.lookup("unit") === "omarchy-v2rayn-tun.service"',rule)
        self.assertNotIn('manage-unit-files',rule)
    @patch.object(control,'is_active',return_value=True)
    @patch.object(control,'tunnel_active',return_value=False)
    def test_verification_refuses_missing_tunnel(self,*_):
        with self.assertRaises(control.Failure):control.check()
    def test_failed_or_untested_never_shown_healthy(self):
        data={'fast':{'type':'Vless','alive':True,'history':[{'delay':90}]},
              'failed':{'type':'Vless','alive':False,'history':[{'delay':0}]},
              'untested':{'type':'Shadowsocks','alive':True,'history':[]},
              'DIRECT':{'type':'Direct','alive':True,'history':[{'delay':1}]}}
        rows=control.proxy_rows(data,'fast')
        self.assertEqual(len(rows),3)
        self.assertEqual(rows[0]['id'],'fast')
        self.assertEqual(sum(r['alive'] for r in rows),1)
        self.assertTrue(rows[0]['selected'])
    @patch.object(control,'settings',return_value={'secret':'secret','apiPort':19091})
    @patch.object(control.urllib.request,'build_opener')
    def test_api_uses_token_and_disables_environment_proxies(self,build,_):
        response=Mock();response.read.return_value=b'{}'
        build.return_value.open.return_value.__enter__.return_value=response
        control.api('/version')
        request=build.return_value.open.call_args.args[0]
        self.assertEqual(request.get_header('Authorization'),'Bearer secret')
        self.assertEqual(build.call_args.args[0].proxies,{})
    @patch.object(control,'start')
    @patch.object(control,'api')
    def test_manual_selection_validates_membership(self,api,_):
        api.return_value={'proxies':{'PROXY':{'all':['AUTO','server']}}}
        with self.assertRaises(control.Failure):control.select('DIRECT')
        self.assertEqual(api.call_count,1)
    @patch.object(control,'start')
    @patch.object(control,'api')
    def test_test_all_does_not_switch_manual_selection(self,api,_):
        api.return_value={'bad':0,'fast':95,'slow':180}
        self.assertIn('95 ms',control.test_all())
        self.assertEqual(api.call_count,1)
        self.assertIn('/group/AUTO/delay',api.call_args.args[0])
    @patch.object(control,'is_active',return_value=True)
    @patch.object(control,'settings',return_value={'subscriptions':[{'id':'sample'}]})
    @patch.object(control.subscriptions,'fetch',return_value=('new-invalid-data',0))
    @patch.object(control,'api',side_effect=control.Failure('rejected'))
    def test_failed_provider_update_restores_cache(self,*_):
        provider=self.directory/'providers'/'sample.yaml'
        provider.parent.mkdir()
        provider.write_text('old-working-data')
        with patch.object(control,'DATA',self.directory):
            with self.assertRaises(control.Failure): control.refresh_subscriptions()
        self.assertEqual(provider.read_text(),'old-working-data')
    def test_comments_before_uris_accepted(self):
        result,skipped=subscriptions.normalize('# title\n# more\nvless://uuid@example.com:443#name\n')
        self.assertTrue(result.startswith('vless://'))
        self.assertEqual(skipped,0)
    def test_plain_ss_auth_normalized_without_losing_password(self):
        import base64
        result,_=subscriptions.normalize('ss://aes-128-gcm:p%40ss@example.com:443#name')
        auth=result.split('://')[1].split('@')[0]
        self.assertEqual(subscriptions.decode64(auth),'aes-128-gcm:p@ss')
    def test_base64_feed_decoded(self):
        import base64
        value=base64.b64encode(b'vless://uuid@example.com:443#name').decode()
        self.assertTrue(subscriptions.normalize(value)[0].startswith('vless://'))
    def test_legacy_ss_decoded(self):
        import base64
        value='ss://'+base64.b64encode(b'aes-128-gcm:password@example.com:443').decode()+'#name'
        result,_=subscriptions.normalize(value)
        self.assertIn('@example.com:443#name',result)
    def test_html_rejected(self):
        with self.assertRaises(ValueError):subscriptions.normalize('<html>Error</html>')
    def test_duplicate_nodes_removed(self):
        uri='vless://uuid@example.com:443#name'
        self.assertEqual(subscriptions.normalize(uri+'\n'+uri)[0],uri+'\n')
    @patch.object(control,'is_active',return_value=True)
    @patch.object(control,'tunnel_active',return_value=True)
    @patch.object(control,'execute')
    def test_connectivity_check_requires_transparent_routing(self,run,_,__):
        run.return_value=Mock(returncode=0,stdout='204 0.125')
        self.assertIn('125 ms',control.check())
        args=run.call_args.args[0]
        self.assertEqual(args[args.index('--noproxy')+1],'*')
        self.assertEqual(args[args.index('--proxy')+1],'')
    @patch.object(control,'shutil')
    @patch.object(control,'execute')
    def test_disconnect_preserves_external_proxy_changes(self,run,shutil):
        shutil.which.return_value='/usr/bin/gsettings'
        backup=self.directory/'previous-proxy.json'
        control.private_json(backup,{'old':['old']*8,'owned':['owned']*8})
        run.return_value=Mock(returncode=0,stdout='external\n')
        with patch.object(control,'CONFIG',self.directory):control.system_proxy(False)
        self.assertFalse(any('set' in call.args[0] for call in run.call_args_list))
        self.assertFalse(backup.exists())

if __name__=='__main__':unittest.main()
