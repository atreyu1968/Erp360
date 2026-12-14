import os
import unittest
from unittest.mock import patch

import deploy
import update_center as u
import update_ui as ui
import test_update_store as fixtures


class UpdateUITest(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.UpdateStoreTest()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.f.init()
        self.flag=self.f.root/ui.FLAG
        self.flag.write_bytes(ui.FLAG_BYTES)

    def invoke(self,action,args=None,**kwargs):
        opts={'confirmed':True,'today':self.f.today}
        opts.update(kwargs)
        return ui.run_action(self.f.root,action,args or {},**opts)

    def stage_args(self):
        return {'manifest':str(self.f.manifest),'folder':str(self.f.folder),'edition':'offline'}

    def test_real_status_stage_recheck_prepare(self):
        state=self.invoke('status')
        self.assertEqual(state['installed_schema'],112)
        self.assertTrue(state['trust_initialized'])
        staged=self.invoke('stage',self.stage_args())
        self.assertFalse(staged['installation_authorized'])
        stage_id=staged['stage_id']
        self.assertTrue(self.invoke('recheck',{'stage_id':stage_id})['rechecked'])
        prepared=self.invoke('prepare',{'stage_id':stage_id})
        self.assertTrue(prepared['sqlite_integrity_verified'])
        self.assertFalse(prepared['installation_authorized'])
        self.assertEqual(self.f.db.read_bytes(),self.f.original)

    def test_allowlist_and_confirmation(self):
        for action,args in [('install',{}),('rollback',{}),('resume',{}),('shell',{}),
                            ('status',{'extra':'x'}),('stage',{'manifest':'x'})]:
            with self.subTest(action=action),self.assertRaises(u.UpdateError):
                self.invoke(action,args)
        with self.assertRaises(u.UpdateError):
            self.invoke('stage',self.stage_args(),confirmed=False)
        self.assertFalse((self.f.root/'update-staging').exists())

    def test_lab_flag_and_pending(self):
        self.flag.unlink()
        with self.assertRaises(FileNotFoundError):
            self.invoke('status')
        self.flag.write_bytes(b'{}')
        with self.assertRaises(u.UpdateError):
            self.invoke('status')
        self.flag.write_bytes(ui.FLAG_BYTES)
        (self.f.root/deploy.INSTALL_PENDING).write_text('{}')
        self.assertTrue(self.invoke('status')['pending'])
        with self.assertRaises(u.UpdateError):
            self.invoke('stage',self.stage_args())

    def test_report_filters_sensitive_and_unexpected_fields(self):
        lines=ui.report_lines({'installed_schema':112,'hr_recovery_verified':True,
                                'installation_authorized':False,'private_key':'secret',
                                'path':'private/file','stage_id':'first\nsecond'})
        text='\n'.join(lines)
        self.assertIn('112',text)
        self.assertIn('Recuperación RRHH: Sí',text)
        self.assertIn('Instalación autorizada: No',text)
        self.assertNotIn('secret',text)
        self.assertNotIn('private/file',text)
        self.assertNotIn('second',text)

    def test_reject_result_that_authorizes_installation(self):
        with patch.object(ui.g,'stage',return_value={'installation_authorized':True}):
            with self.assertRaises(u.UpdateError):
                self.invoke('stage',self.stage_args())

    def test_busy_lock(self):
        with deploy.locked(self.f.root):
            with self.assertRaises(RuntimeError):
                self.invoke('status')

    @unittest.skipUnless(os.environ.get('ERP360_TEST_GUI')=='1','GUI requires a display')
    def test_real_window_controls_and_worker(self):
        import tkinter as tk
        from tkinter import ttk
        import time
        window=tk.Tk()
        self.addCleanup(window.destroy)
        calls=[]
        def runner(root,action,args,**kwargs):
            calls.append((action,args))
            return {'stage_id':'stage-12345678','installation_authorized':False}
        widgets=ui.build_window(window,self.f.root,runner=runner)
        window.update()
        self.assertEqual(set(widgets['buttons']),set(ui.FIELDS))
        def walk(parent):
            for child in parent.winfo_children():
                yield child
                yield from walk(child)
        disabled={child.cget('text'):str(child.cget('state')) for child in walk(window)
                  if isinstance(child,ttk.Button) and child.cget('text') in ('Instalar actualización','Publicar rollback')}
        self.assertEqual(disabled,{'Instalar actualización':'disabled','Publicar rollback':'disabled'})
        widgets['buttons']['status'].invoke()
        deadline=time.monotonic()+5
        while widgets['variables']['stage_id'].get()!='stage-12345678' and time.monotonic()<deadline:
            window.update()
            time.sleep(.02)
        self.assertEqual(calls,[('status',{})])
        self.assertEqual(widgets['variables']['stage_id'].get(),'stage-12345678')
        self.assertIn('Instalación autorizada: No',widgets['log'].get('1.0','end'))
        self.assertEqual(str(widgets['buttons']['status'].cget('state')),'normal')


if __name__=='__main__':
    unittest.main()
