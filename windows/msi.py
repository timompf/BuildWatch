"""Schreibt die Paketbeschreibung für wixl: msi.py ORDNER VERSION AUSGABE.wxs"""
import sys
import uuid
from pathlib import Path
from xml.sax.saxutils import quoteattr as q

root, version, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
NS = uuid.UUID("b8f1f3c9-0f5e-4f0b-9b57-6a3f3a1d7c52")  # nie ändern: daraus entstehen die festen Kennungen
UPGRADE = str(uuid.uuid5(NS, "upgrade")).upper()
ids, xml = [], []


def key(kind, rel):
    return kind + uuid.uuid5(NS, rel).hex


def comp(rel):
    i = key("c", rel)
    ids.append(i)
    return f'<Component Id="{i}" Guid="{str(uuid.uuid5(NS, rel)).upper()}" Win64="yes">'


def walk(d):
    for p in sorted(d.iterdir()):
        rel = p.relative_to(root).as_posix()
        if p.is_dir():
            xml.append(f'<Directory Id="{key("d", rel)}" Name={q(p.name)}>')
            walk(p)
            xml.append("</Directory>")
        elif rel == "BuildWatch.exe":
            sc = 'Target="[INSTALLDIR]BuildWatch.exe" WorkingDirectory="INSTALLDIR" Icon="buildwatch.ico" IconIndex="0" Advertise="no"'
            xml.append(comp(rel) + f'<File Id="BuildWatchExe" Name="BuildWatch.exe" Source={q(str(p))} KeyPath="yes"/>'
                       f'<Shortcut Id="StartMenu" Directory="ProgramMenuFolder" Name="BuildWatch" {sc}/>'
                       f'<Shortcut Id="Desktop" Directory="DesktopFolder" Name="BuildWatch" {sc}/>'
                       + reg(".buildwatch", "BuildWatch.Projekt") + reg("BuildWatch.Projekt", "BuildWatch-Projekt")
                       + reg(r"BuildWatch.Projekt\DefaultIcon", "[INSTALLDIR]BuildWatch.exe,0")
                       + reg(r"BuildWatch.Projekt\shell\open\command", '"[INSTALLDIR]BuildWatch.exe" "%1"') + "</Component>")
        else:
            xml.append(comp(rel) + f'<File Id="{key("f", rel)}" Name={q(p.name)} Source={q(str(p))} KeyPath="yes"/></Component>')


def reg(k, v):
    return f'<RegistryValue Root="HKLM" Key={q("Software\\Classes\\" + k)} Type="string" Value={q(v)}/>'


walk(root)
# REINSTALLMODE amus: Windows entscheidet vor dem Entfernen der alten Fassung, welche Dateien es kopiert. Ohne „a“ lässt es
# gleich alte Bibliotheken aus, entfernt sie danach mit der alten Fassung, und sie fehlen.
out.write_text(f'''<?xml version="1.0" encoding="utf-8"?>
<Wix xmlns="http://schemas.microsoft.com/wix/2006/wi">
<Product Id="*" Name="BuildWatch" Language="1031" Codepage="1252" Version="{version}" Manufacturer="timompf" UpgradeCode="{UPGRADE}">
<Package InstallerVersion="500" Compressed="yes" InstallScope="perMachine" Platform="x64" Languages="1031"
 Description="BuildWatch {version}" Manufacturer="timompf"/>
<MajorUpgrade AllowSameVersionUpgrades="yes" DowngradeErrorMessage="Eine neuere Version von BuildWatch ist bereits installiert."/>
<Condition Message="BuildWatch braucht Windows 10 oder 11 mit 64 Bit.">Installed OR VersionNT64 &gt;= 603</Condition>
<Media Id="1" Cabinet="buildwatch.cab" EmbedCab="yes"/>
<Icon Id="buildwatch.ico" SourceFile="{out.parent / "buildwatch.ico"}"/>
<Property Id="ARPPRODUCTICON" Value="buildwatch.ico"/>
<Property Id="ARPNOMODIFY" Value="1"/>
<Property Id="REINSTALLMODE" Value="amus"/>
<Directory Id="TARGETDIR" Name="SourceDir">
<Directory Id="ProgramMenuFolder"/><Directory Id="DesktopFolder"/>
<Directory Id="ProgramFiles64Folder"><Directory Id="INSTALLDIR" Name="BuildWatch">
{chr(10).join(xml)}
</Directory></Directory></Directory>
<Feature Id="Main" Level="1" Title="BuildWatch">
{chr(10).join(f'<ComponentRef Id="{i}"/>' for i in ids)}
</Feature></Product></Wix>
''', "utf-8")
print(len(ids), "Dateien")
