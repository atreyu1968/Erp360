import os
import shutil
import sqlite3
import sys
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import deploy
import update_center as u
import update_preparation as p
import update_business_validation as v
import update_staging as g
import test_update_store as fixtures
import test_v03 as base
import hr_private
from test_hr_documents import pdf


class BusinessValidationTest(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.UpdateStoreTest()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.erp=base.V03()
        self.addCleanup(self.erp.doCleanups)
        self.erp.setUp()
        q=self.erp.req
        a,pa=self.erp.a,self.erp.pa
        ep=pa+'/hr'
        center=q(a,'POST',pa+'/centers',{'code':'HR','name':'Central'})['id']
        dep=q(a,'POST',ep+'/departments',{'code':'ADM','name':'Administración'})['id']
        pos=q(a,'POST',ep+'/positions',{'code':'AUX','name':'Auxiliar','department_id':dep})['id']
        worker=q(a,'POST',ep+'/workers',{'code':'T1','given_name':'Persona','surnames':'Ficticia',
                 'center_id':center,'position_id':pos,'reason':'Inicial'})['id']
        self.key=self.f.folder/'hr.key'
        hr_private.init_key(self.key)
        self.wrong=self.f.folder/'wrong.key'
        hr_private.init_key(self.wrong)
        self.secret='FICTICIO-PRIVADO-VALIDACION'
        with patch.dict(os.environ,{'ERP_HR_PRIVATE_LAB':'1','ERP_HR_KEY_FILE':str(self.key)}):
            q(a,'PUT',ep+'/workers/'+str(worker)+'/private',
              {'revision':0,'data':{'document_type':'OTRO','document_number':self.secret,
               'social_security':'FICTICIO','address':'FICTICIO','iban':'FICTICIO'}})
            response=a.post(ep+'/workers/'+str(worker)+'/documents?category=contract',
                            content=pdf('FICTICIO-DOCUMENTO'),headers={'Content-Type':'application/pdf'})
            self.assertEqual(response.status_code,200,response.text)
        # Import a consistent synthetic ERP database into the laboratory installation.
        self.f.db.unlink()
        with closing(sqlite3.connect(base.erp.DB)) as src, closing(sqlite3.connect(self.f.db)) as dest:
            src.backup(dest)
            dest.execute('PRAGMA journal_mode=DELETE')
        self.original=self.f.db.read_bytes()
        self.f.init()
        self.stage=g.stage(self.f.root,self.f.manifest,self.f.folder,'offline',
                           confirm=True,today=self.f.today)
        self.release=self.f.root/'releases'/'fixture'
        source=Path(__file__).resolve().parents[1]
        for path in source.glob('*.py'):
            shutil.copy2(path,self.release/path.name)
        # Installed-release code is real; use CI interpreter with full dependencies.
        shutil.copytree(source/'static',self.release/'static')

    def prepare(self):
        return p.prepare(self.f.root,self.stage['stage_id'],confirm=True,today=self.f.today)

    def validate(self,result,key=None,**kwargs):
        opts={'confirm':True,'today':self.f.today}
        opts.update(kwargs)
        with patch.object(deploy,'py',return_value=Path(sys.executable)), \
             patch.dict(os.environ,{'ERP_HR_KEY_FILE':str(key or self.key)}):
            return v.validate(self.f.root,result['preparation_id'],**opts)

    def test_real_business_and_hr_recovery(self):
        result=self.prepare()
        work=p.area(self.f.root)/result['preparation_id']
        original={name:(work/name).read_bytes() for name in (p.BACKUP,p.REHEARSAL,p.RECEIPT)}
        state=self.f.state.read_bytes()
        verified=self.validate(result)
        self.assertTrue(verified['business_integrity_verified'])
        self.assertTrue(verified['hr_recovery_verified'])
        self.assertEqual(verified['validated_copies'],2)
        self.assertFalse(verified['installation_authorized'])
        self.assertFalse(verified['validation_persisted'])
        self.assertNotIn(self.secret,str(verified))
        self.assertEqual(self.f.db.read_bytes(),self.original)
        self.assertEqual(self.f.state.read_bytes(),state)
        self.assertEqual({name:(work/name).read_bytes() for name in original},original)

    def test_wrong_and_missing_key_fail_closed(self):
        result=self.prepare()
        work=p.area(self.f.root)/result['preparation_id']
        before=(work/p.BACKUP).read_bytes()
        for key in (self.wrong,self.f.folder/'absent.key'):
            with self.subTest(key=key.name),self.assertRaises(u.UpdateError) as error:
                self.validate(result,key)
            self.assertNotIn(self.secret,str(error.exception))
        self.assertEqual((work/p.BACKUP).read_bytes(),before)
        self.assertEqual(self.f.db.read_bytes(),self.original)

    def test_business_inconsistency_with_structurally_valid_sqlite(self):
        company=int(self.erp.pa.rsplit('/',1)[1])
        with closing(sqlite3.connect(self.f.db)) as c:
            c.execute("UPDATE memberships SET role='consulta' WHERE company_id=?",(company,))
            c.commit()
        result=self.prepare()
        self.assertTrue(result['sqlite_integrity_verified'])
        with self.assertRaises(u.UpdateError):
            self.validate(result)

    def test_modified_copy_rejected_before_verifier(self):
        result=self.prepare()
        work=p.area(self.f.root)/result['preparation_id']
        (work/p.REHEARSAL).write_bytes(b'altered')
        with patch.object(v,'verify_copy') as verifier:
            with self.assertRaises(u.UpdateError):
                self.validate(result)
            verifier.assert_not_called()

    def test_confirmation_and_lock(self):
        result=self.prepare()
        with self.assertRaises(u.UpdateError):
            self.validate(result,confirm=False)
        with deploy.locked(self.f.root):
            with self.assertRaises(RuntimeError):
                self.validate(result)

    def test_verifier_mutation_detected(self):
        result=self.prepare()
        def mutate(release,path,schema):
            with closing(sqlite3.connect(path)) as c:
                c.execute('CREATE TABLE changed (value TEXT)')
                c.commit()
        with patch.object(v,'verify_copy',side_effect=mutate):
            with self.assertRaises(u.UpdateError):
                self.validate(result)
        self.assertEqual(self.f.db.read_bytes(),self.original)


if __name__=='__main__':
    unittest.main()
