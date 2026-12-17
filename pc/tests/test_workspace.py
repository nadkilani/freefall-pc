"""Compile the same C# store the desktop ships. All writes stay in pytest's private folder."""
import os
from pathlib import Path
import subprocess

import pytest

PC = Path(__file__).resolve().parents[1]
CSC = Path(os.environ.get("WINDIR", "C:/Windows")) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows account encryption")


def run_checks(tmp_path, checks, *sources):
    driver = tmp_path / "Driver.cs"
    driver.write_text("""
using System;
using System.IO;
using System.Linq;
class Driver {
    static void Expect(bool ok){if(!ok)throw new Exception("Assertion failed");}
    static void Main(){
        string folder=Environment.CurrentDirectory;
""" + checks + """
    }
}
""", encoding="utf-8")
    exe = tmp_path / "Test.exe"
    subprocess.run([str(CSC), "/nologo", "/r:System.Security.dll", "/r:System.Web.Extensions.dll",
                    "/out:" + str(exe), str(driver), str(PC / "features/workspace/Notebook.cs"),
                    *(str(PC / "features/workspace" / f) for f in sources)],
                   check=True, timeout=30, cwd=tmp_path)
    subprocess.run([str(exe)], check=True, cwd=tmp_path, timeout=15)


def test_encrypted_recall_is_atomic_and_exclusive(tmp_path):
    run_checks(tmp_path, """
        var file=Path.Combine(folder,"workspace.dat");
        using(var b=new Notebook(folder)){
            var n=b.Save(null,"Weekly plan","secret sample");
            bool busy=false;
            try{using(var other=new Notebook(folder)){} }catch(IOException){busy=true;}
            Expect(busy);
            bool failed=false;
            using(var locked=File.Open(file,FileMode.Open,FileAccess.Read,FileShare.Read)){
                try{b.Save(n,"Changed","blocked");}catch(IOException){failed=true;}
            }
            Expect(failed && b.Find("blocked").Count()==0);
        }
        var bytes=File.ReadAllBytes(file);
        Expect(!System.Text.Encoding.UTF8.GetString(bytes).Contains("secret sample"));
        using(var b=new Notebook(folder)){
            var n=b.Find("PLAN sample").Single();
            b.Remove(n);
            Expect(!b.Find("").Any());
            b.Save(null,"A","one");b.Save(null,"B","two");b.Remove(null);
        }
        using(var b=new Notebook(folder)){Expect(!b.Find("").Any());}
        File.WriteAllText(file,"broken");
        bool rejected=false;
        try{using(var b=new Notebook(folder)){} }catch(System.Security.Cryptography.CryptographicException){rejected=true;}
        Expect(rejected && File.ReadAllText(file)=="broken");
    """)
