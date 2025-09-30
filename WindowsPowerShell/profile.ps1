conda activate py38
#region conda initialize
# !! Contents within this block are managed by 'conda init' !!
If (Test-Path "E:\conda\Scripts\conda.exe") {
    (& "E:\conda\Scripts\conda.exe" "shell.powershell" "hook") | Out-String | ?{$_} | Invoke-Expression
}
#endregion

