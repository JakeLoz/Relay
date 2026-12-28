; Compile via build.py with Inno Setup 7. Only a missing Visual C++ prerequisite needs a download.
[Setup]
AppId=JakeLoz.Relay
AppName=Relay
AppVersion={#RelayVersion}
AppPublisher=JakeLoz
AppPublisherURL=https://github.com/JakeLoz/Relay
AppUpdatesURL=https://github.com/JakeLoz/Relay/releases
AppSupportURL=https://github.com/JakeLoz/Relay/issues
VersionInfoVersion={#RelayVersion}.0
VersionInfoDescription=Relay Setup
VersionInfoProductName=Relay
DefaultDirName={localappdata}\Programs\Relay
DefaultGroupName=Relay
DisableProgramGroupPage=yes
AllowNoIcons=yes
PrivilegesRequired=lowest
SetupArchitecture=x64
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
MinVersion=10.0
WizardStyle=modern
WizardSizePercent=115
SetupIconFile=..\assets\Relay.ico
UninstallDisplayIcon={app}\Relay.exe
OutputBaseFilename=Relay-Setup-{#RelayVersion}-x64
Compression=lzma2/normal
SolidCompression=yes
SetupLogging=yes
DisableWelcomePage=no
DisableReadyPage=no
DisableDirPage=no
RestartApplications=no
CloseApplications=yes
ChangesEnvironment=no

[Messages]
WelcomeLabel1=Install Relay {#RelayVersion}
WelcomeLabel2=Run GGUF models on this PC. Relay includes Python, the desktop interface and the llama.cpp Vulkan runtime.%n%nYou will see the destination, prerequisites and shortcuts before setup copies files. No models are included. You choose what to import or download after launch.%n%nRelay installs offline when the Visual C++ runtime is present. If it is missing, setup asks before downloading it from Microsoft.
FinishedLabel=Relay is installed. Open Relay to import a GGUF file or choose Download to browse public models on Hugging Face.%n%nA detailed setup log is available below. It may include your Windows user name and file paths.

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; Flags: unchecked

[Files]
Source: "{#SourceDir}\Relay.exe"; DestDir: "{app}"; Flags: ignoreversion; AfterInstall: ReportFile
Source: "{#SourceDir}\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs; AfterInstall: ReportFile

[Icons]
Name: "{group}\Relay"; Filename: "{app}\Relay.exe"; WorkingDir: "{app}"
Name: "{userdesktop}\Relay"; Filename: "{app}\Relay.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\Relay.exe"; Description: "Launch Relay"; Flags: nowait postinstall skipifsilent
Filename: "{sys}\notepad.exe"; Parameters: """{log}"""; Description: "Open the full setup log in Notepad"; Flags: nowait postinstall skipifsilent unchecked

[Code]
var
  Details: TNewMemo;
  FileCount: Integer;
  DownloadPage: TDownloadWizardPage;

function NeedsVC: Boolean;
begin
  Result := not (FileExists(ExpandConstant('{sys}\msvcp140.dll')) and
                 FileExists(ExpandConstant('{sys}\vcomp140.dll')) and
                 FileExists(ExpandConstant('{sys}\vcruntime140_1.dll')) and
                 FileExists(ExpandConstant('{sys}\vcruntime140.dll')));
end;

function HasVulkan: Boolean;
begin
  Result := FileExists(ExpandConstant('{sys}\vulkan-1.dll'));
end;

procedure InitializeWizard;
begin
  DownloadPage := CreateDownloadPage('Microsoft Visual C++ x64',
    'Downloading the required runtime from Microsoft and verifying its SHA-256 checksum.', nil);
  Details := TNewMemo.Create(WizardForm);
  Details.Parent := WizardForm.InstallingPage;
  Details.Left := WizardForm.ProgressGauge.Left;
  Details.Top := WizardForm.ProgressGauge.Top + WizardForm.ProgressGauge.Height + ScaleY(14);
  Details.Width := WizardForm.ProgressGauge.Width;
  Details.Height := WizardForm.InstallingPage.ClientHeight - Details.Top - ScaleY(6);
  Details.Anchors := [akLeft, akTop, akRight, akBottom];
  Details.ReadOnly := True;
  Details.WordWrap := False;
  Details.ScrollBars := ssBoth;
  Details.Font.Name := 'Consolas';
  Details.Font.Size := 9;
end;

function UpdateReadyMemo(Space, NewLine, UserInfo, DirInfo, TypeInfo, Components,
  GroupInfo, Tasks: String): String;
var
  VC, GPU: String;
begin
  if NeedsVC then
    VC := 'Microsoft Visual C++ x64 is missing. With your approval, setup will download it from Microsoft. Installation may require administrator approval.'
  else
    VC := 'Microsoft Visual C++ x64 libraries found. No system install needed.';
  if HasVulkan then
    GPU := 'Vulkan loader found. A compatible graphics driver is required.'
  else
    GPU := 'Vulkan loader missing. Install your graphics driver before proceeding.';
  Result := DirInfo + NewLine + NewLine + 'Included' + NewLine +
    Space + 'Relay, Python, Tcl/Tk, llama.cpp, local help and licenses' + NewLine +
    Space + 'Start menu shortcut and Windows uninstall entry for this user' + NewLine;
  if Tasks <> '' then Result := Result + Tasks + NewLine;
  Result := Result + NewLine + 'System checks' + NewLine + Space + GPU + NewLine +
    Space + VC + NewLine + NewLine + 'Data and logs' + NewLine +
    Space + 'App data stays in ' + ExpandConstant('{localappdata}\Relay') + NewLine +
    Space + 'Setup log: ' + ExpandConstant('{log}');
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  Result := '';
  if not HasVulkan then begin
    Result := 'Setup could not find the Vulkan loader. Install the current graphics driver for your GPU, then retry.';
    Exit;
  end;
  Log('Vulkan loader present.');
  if not NeedsVC then begin
    Log('Visual C++ x64 libraries present. Skipping the redistributable.');
    Exit;
  end;
  if WizardSilent then begin
    Result := 'Microsoft Visual C++ x64 required. Run setup interactively or install it first.';
    Exit;
  end;
  if MsgBox('Relay needs Microsoft Visual C++ x64.' + #13#10#13#10 +
    'Download version 14.52.37025 from download.visualstudio.microsoft.com, verify its checksum and open Microsoft Setup?' + #13#10#13#10 +
    'This system component is shared with other applications. Removing Relay will leave it installed.',
    mbConfirmation, MB_YESNO or MB_DEFBUTTON2) <> IDYES then begin
    Result := 'Download declined. Install Microsoft Visual C++ x64 before retrying.';
    Exit;
  end;
  Log('Downloading the user-approved Microsoft Visual C++ x64 prerequisite.');
  DownloadPage.Clear;
  DownloadPage.Add('https://download.visualstudio.microsoft.com/download/pr/c5d455ba-0384-409f-a5c4-c8faba4b0205/7ACA0477C32519E54D888102ECF02495C8C05F83D61858A73BF75958DDC29835/VC_redist.x64.exe',
    'vc_redist.x64.exe', '7ACA0477C32519E54D888102ECF02495C8C05F83D61858A73BF75958DDC29835');
  DownloadPage.Show;
  try
    try
      DownloadPage.Download;
    except
      Result := 'Visual C++ download or verification failed. ' + GetExceptionMessage;
      Exit;
    end;
  finally
    DownloadPage.Hide;
  end;
  Log('Verified SHA-256. Starting the Microsoft installer.');
  if not Exec(ExpandConstant('{tmp}\vc_redist.x64.exe'), '/install /norestart', '',
              SW_SHOW, ewWaitUntilTerminated, Code) then
    Result := 'Could not launch the Visual C++ installer. ' + SysErrorMessage(Code)
  else if (Code = 3010) or (Code = 1641) then begin
    NeedsRestart := True;
    Result := 'Restart Windows to finish the Visual C++ installation, then run Relay Setup again.';
  end else if (Code <> 0) or NeedsVC then
    Result := 'Microsoft Visual C++ setup did not complete (code ' + IntToStr(Code) +
      '). Install or repair the x64 runtime and retry.';
end;

procedure Activity(Line: String);
begin
  if Details.Lines.Count >= 100 then Details.Lines.Delete(0);
  Details.Lines.Add(Line);
  SendMessage(Details.Handle, $0115, 7, 0);
end;

procedure ReportFile;
var
  Item: String;
begin
  FileCount := FileCount + 1;
  Item := CurrentFileName;
  Delete(Item, 1, Length(ExpandConstant('{app}\')));
  Activity(IntToStr(FileCount) + '  Copied  ' + Item);
end;

procedure CurStepChanged(Step: TSetupStep);
begin
  if Step = ssInstall then begin
    Activity('Installing Relay {#RelayVersion} for this Windows user');
    Activity('Destination: ' + ExpandConstant('{app}'));
    Activity('Setup log: ' + ExpandConstant('{log}'));
  end;
  if Step = ssPostInstall then begin
    Log(Format('Relay: %d packaged files copied.', [FileCount]));
    Activity('Finished copying ' + IntToStr(FileCount) + ' files.');
  end;
end;
