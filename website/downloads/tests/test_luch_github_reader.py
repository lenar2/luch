import concurrent.futures,hashlib,json,os
from pathlib import Path
import subprocess,sys,tempfile,unittest

SCRIPT=Path(__file__).resolve().parents[1]/"luch-github-reader.py"
class ClientDistribution(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.base=Path(tmp.name)
        self.home=self.base/"home";self.home.mkdir()
        self.bin=self.base/"bin";self.bin.mkdir()
        self.env={"HOME":str(self.home),"PATH":str(self.bin)+os.pathsep+os.environ["PATH"],
                  "LC_ALL":"C.UTF-8","GIT_CONFIG_NOSYSTEM":"1"}
        self.target=self.home/".local/lib/luch-github/adapter.py"
    def command(self,*args,check=True,script=SCRIPT):
        cp=subprocess.run([sys.executable,str(script),*args],capture_output=True,text=True,env=self.env,check=check)
        return json.loads(cp.stdout)
    def test_clean_install_reinstall_real_git_and_unknown_action(self):
        self.assertFalse(self.target.exists())
        self.assertEqual(self.command("selected_repo_probe","{}",check=False)["ok"],False)
        self.assertFalse(self.target.exists())
        with concurrent.futures.ThreadPoolExecutor() as pool:
            results=list(pool.map(lambda _:self.command("--install")["status"],range(3)))
        self.assertCountEqual(results,["installed","already_installed","already_installed"])
        self.assertEqual(self.target.read_bytes(),SCRIPT.read_bytes())
        self.assertEqual(self.target.stat().st_mode & 0o777,0o700)
        self.assertFalse(list(self.target.parent.glob(".luch-install-*")))
        for operation in ["write","delete","unknown"]:
            self.assertEqual(self.command(operation,"{}",script=self.target,check=False)["error"],"UNSUPPORTED_ACTION")
        repo=self.base/"repo";repo.mkdir()
        def git(*args):
            return subprocess.run(["git",*args],cwd=repo,env=self.env,capture_output=True,check=True)
        git("init","-qb","main")
        fixture="Пример\r\n".encode()
        (repo/"-example").write_bytes(fixture);git("add","--","-example")
        git("-c","user.name=Fixture","-c","user.email=test@example.test","commit","-qm","fixture")
        git("config","--global","url."+repo.as_uri()+".insteadOf","https://github.com/acme/manual.git")
        gh=self.bin/"gh";gh.write_text("""#!/bin/sh
if [ "$1" = "api" ] && [ "$4" = "repos/acme/manual" ]; then
  echo '{"full_name":"Acme/Manual","id":681}'
  exit 0
fi
exit 1
""")
        gh.chmod(0o700)
        action=lambda op,**args:self.command(op,json.dumps(args),script=self.target)
        self.assertEqual(action("selected_repo_probe",repo="acme/manual"),{"ok":True,"repo":"acme/manual","repo_id":"681"})
        row=action("selected_repo_file",repo="acme/manual",repo_id="681",path="./-example")
        self.assertEqual(row["ref"],"main");self.assertEqual(row["path"],"-example")
        self.assertEqual(row["text"].encode(),fixture)
        self.assertEqual(row["sha"],hashlib.sha1(b"blob "+str(len(fixture)).encode()+b"\x00"+fixture).hexdigest())
        self.assertFalse(self.command("selected_repo_file",json.dumps({"repo":"acme/manual","repo_id":"682","path":"-example"}),
                                     script=self.target,check=False)["ok"])
    def test_unrelated_existing_file_and_symlink_preserved(self):
        self.target.parent.mkdir(parents=True)
        self.target.write_bytes(b"third-party adapter");self.target.chmod(0o741)
        self.assertEqual(self.command("--install",check=False)["error"],"EXISTING_ADAPTER_PRESERVED")
        self.assertEqual(self.target.read_bytes(),b"third-party adapter");self.assertEqual(self.target.stat().st_mode&0o777,0o741)
        self.target.unlink();self.target.symlink_to(self.base/"another")
        self.assertEqual(self.command("--install",check=False)["error"],"EXISTING_ADAPTER_PRESERVED")
        self.assertTrue(self.target.is_symlink());self.assertFalse((self.base/"another").exists())

if __name__=="__main__":unittest.main()
