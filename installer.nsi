Unicode True
!include "MUI2.nsh"
!include "FileFunc.nsh"
!include "LogicLib.nsh"

!define APP_NAME "SystemDetails"
!define APP_PUBLISHER "Mithun-S-0071"
!ifndef APP_VERSION
    !define APP_VERSION "1.1.2.0"
!endif
!ifndef APP_VERSION_SHORT
    !define APP_VERSION_SHORT "1.1.2"
!endif
!define APP_EXE "SystemDetails.exe"
!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}"

Name "${APP_NAME} v${APP_VERSION_SHORT}"
OutFile "output\SystemDetails_Setup_v${APP_VERSION_SHORT}.exe"
InstallDir "$PROGRAMFILES64\${APP_NAME}"
InstallDirRegKey HKLM "${UNINSTALL_KEY}" "InstallLocation"
RequestExecutionLevel admin

SetCompressor /SOLID lzma
SetCompressorDictSize 32

VIProductVersion "${APP_VERSION}"
VIAddVersionKey "ProductName" "${APP_NAME}"
VIAddVersionKey "CompanyName" "${APP_PUBLISHER}"
VIAddVersionKey "LegalCopyright" "Copyright (c) ${APP_PUBLISHER}. MIT License."
VIAddVersionKey "FileDescription" "SystemDetails Hardware Intelligence & System Diagnostics Installer"
VIAddVersionKey "FileVersion" "${APP_VERSION}"
VIAddVersionKey "ProductVersion" "${APP_VERSION}"

!define MUI_ABORTWARNING
!define MUI_ICON "build\icon.ico"
!define MUI_UNICON "build\icon.ico"
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "Launch ${APP_NAME}"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "LICENSE"
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "English"

Function .onInit
    ; Locate any existing installation across 64-bit, 32-bit (WOW6432Node), and HKCU views
    ; so upgrades automatically target and overwrite the previous version cleanly.
    StrCpy $0 ""
    SetRegView 64
    ReadRegStr $0 HKLM "${UNINSTALL_KEY}" "InstallLocation"
    ${If} $0 == ""
        SetRegView 32
        ReadRegStr $0 HKLM "${UNINSTALL_KEY}" "InstallLocation"
    ${EndIf}
    ${If} $0 == ""
        SetRegView 64
        ReadRegStr $0 HKCU "${UNINSTALL_KEY}" "InstallLocation"
    ${EndIf}
    ${If} $0 == ""
        SetRegView 32
        ReadRegStr $0 HKCU "${UNINSTALL_KEY}" "InstallLocation"
    ${EndIf}

    ${If} $0 != ""
        StrCpy $INSTDIR $0
    ${EndIf}
    SetRegView 64
FunctionEnd

Function un.onInit
    SetRegView 64
FunctionEnd

Section "SystemDetails Application" SecMain
    SetOverwrite on

    ; Stop any running instance so binaries and runtime files can be overwritten cleanly
    nsExec::ExecToStack '"$SYSDIR\taskkill.exe" /F /IM "${APP_EXE}" /T'
    Pop $0
    Pop $1
    ${If} $0 == 0
        Sleep 500
    ${EndIf}

    ; Remove previous application payload in $INSTDIR so the newer version overwrites cleanly
    Delete "$INSTDIR\${APP_EXE}"
    Delete "$INSTDIR\WebView2Loader.dll"
    Delete "$INSTDIR\Uninstall.exe"
    RMDir /r "$INSTDIR\src"
    RMDir /r "$INSTDIR\backend"
    RMDir /r "$INSTDIR\python"

    SetOutPath "$INSTDIR"

    File "output\SystemDetails.exe"
    File "output\WebView2Loader.dll"

    SetOutPath "$INSTDIR\src"
    File /r "output\src\*.*"

    SetOutPath "$INSTDIR\backend"
    File /r "output\backend\*.*"

    SetOutPath "$INSTDIR\python"
    File /r "output\python\*.*"

    SetOutPath "$INSTDIR"
    WriteUninstaller "$INSTDIR\Uninstall.exe"

    ; Shortcuts
    CreateDirectory "$SMPROGRAMS\${APP_NAME}"
    CreateShortCut "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\${APP_EXE}" 0
    CreateShortCut "$SMPROGRAMS\${APP_NAME}\Uninstall ${APP_NAME}.lnk" "$INSTDIR\Uninstall.exe" "" "$INSTDIR\Uninstall.exe" 0
    CreateShortCut "$DESKTOP\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\${APP_EXE}" 0

    ; Remove legacy 32-bit/HKCU uninstall keys to avoid duplicate entries, then register in 64-bit view
    SetRegView 32
    DeleteRegKey HKLM "${UNINSTALL_KEY}"
    DeleteRegKey HKCU "${UNINSTALL_KEY}"
    SetRegView 64
    DeleteRegKey HKCU "${UNINSTALL_KEY}"

    ; Add/Remove Programs Registration
    WriteRegStr HKLM "${UNINSTALL_KEY}" "DisplayName" "${APP_NAME} - Hardware Intelligence & System Diagnostics"
    WriteRegStr HKLM "${UNINSTALL_KEY}" "Publisher" "${APP_PUBLISHER}"
    WriteRegStr HKLM "${UNINSTALL_KEY}" "DisplayVersion" "${APP_VERSION_SHORT}"
    WriteRegStr HKLM "${UNINSTALL_KEY}" "DisplayIcon" "$INSTDIR\${APP_EXE}"
    WriteRegStr HKLM "${UNINSTALL_KEY}" "InstallLocation" "$INSTDIR"
    WriteRegStr HKLM "${UNINSTALL_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
    WriteRegStr HKLM "${UNINSTALL_KEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
    WriteRegDWORD HKLM "${UNINSTALL_KEY}" "NoModify" 1
    WriteRegDWORD HKLM "${UNINSTALL_KEY}" "NoRepair" 1

    ; Compute Installed Size in KB
    ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
    IntFmt $0 "0x%08X" $0
    WriteRegDWORD HKLM "${UNINSTALL_KEY}" "EstimatedSize" "$0"
SectionEnd

Section "Uninstall"
    nsExec::ExecToStack '"$SYSDIR\taskkill.exe" /F /IM "${APP_EXE}" /T'
    Pop $0
    Pop $1
    ${If} $0 == 0
        Sleep 500
    ${EndIf}

    Delete "$DESKTOP\${APP_NAME}.lnk"
    Delete "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk"
    Delete "$SMPROGRAMS\${APP_NAME}\Uninstall ${APP_NAME}.lnk"
    RMDir "$SMPROGRAMS\${APP_NAME}"

    Delete "$INSTDIR\SystemDetails.exe"
    Delete "$INSTDIR\WebView2Loader.dll"
    Delete "$INSTDIR\Uninstall.exe"
    RMDir /r "$INSTDIR\src"
    RMDir /r "$INSTDIR\backend"
    RMDir /r "$INSTDIR\python"
    RMDir "$INSTDIR"

    SetRegView 32
    DeleteRegKey HKLM "${UNINSTALL_KEY}"
    DeleteRegKey HKCU "${UNINSTALL_KEY}"
    SetRegView 64
    DeleteRegKey HKLM "${UNINSTALL_KEY}"
    DeleteRegKey HKCU "${UNINSTALL_KEY}"
SectionEnd
