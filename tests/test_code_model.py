import io
import json
import os
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from pde_agent.model import CodeModelClient,make_client,load_env


class CodeModelTests(unittest.TestCase):
    def test_dedicated_endpoint_uses_own_key_and_omits_vendor_fields(self):
        seen={}
        def respond(request,timeout):
            seen.update(url=request.full_url,body=json.loads(request.data),authorization=request.get_header('Authorization'))
            return io.BytesIO(json.dumps({'choices':[{'message':{'content':'{}'}}],'model':'coder-returned'}).encode())
        with patch('urllib.request.urlopen',side_effect=respond):
            client=CodeModelClient('test-coder','https://example.org/v1','dedicated-test-only')
            _,meta=client.request_completion('test',{})
        self.assertEqual(seen['url'],'https://example.org/v1/chat/completions')
        self.assertEqual(seen['authorization'],'Bearer dedicated-test-only')
        self.assertNotIn('thinking',seen['body'])
        self.assertNotIn('dedicated-test-only',json.dumps(meta))

    def test_missing_code_key_never_falls_back_to_deepseek_key(self):
        with patch.dict(os.environ,{'DEEPSEEK_API_KEY':'deepseek-test-only'},clear=True),patch('pde_agent.model.load_env'):
            with self.assertRaisesRegex(ValueError,'CODE_LLM_API_KEY'):
                CodeModelClient('coder','https://example.org/v1')

    def test_env_factory_and_optional_json_mode(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{},clear=True):
            path=Path(tmp)/'test.env'
            path.write_text('LLM_BACKEND=code-model\nCODE_LLM_MODEL=test-coder\nCODE_LLM_API_KEY=test-only\nCODE_LLM_BASE_URL=https://example.org/v1\nCODE_LLM_JSON_MODE=0\n',encoding='utf-8')
            load_env(path)
            with patch('pde_agent.model.load_env'):
                client=make_client()
            self.assertIsInstance(client,CodeModelClient)
            self.assertEqual(client.model,'test-coder')
            self.assertNotIn('response_format',client.request_body('x',{},10))
