$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
try {
    Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
    $request = [Console]::In.ReadToEnd() | ConvertFrom-Json
    $process = Get-Process -Id $request.pid
    if ($process.Path -ne $request.exe) { throw 'Process does not match selected RobotLab.exe' }
    if ($request.action -in 'legacy_list','legacy_invoke') {
        Add-Type -Path (Join-Path $PSScriptRoot 'AccessibleControls.cs') -ReferencedAssemblies Accessibility
        if ($request.action -eq 'legacy_list') {
            $handle = $process.MainWindowHandle
            if ($handle -eq [IntPtr]::Zero) {
                $element = [Windows.Automation.AutomationElement]
                $matchPid = [Windows.Automation.PropertyCondition]::new($element::ProcessIdProperty, [int]$process.Id)
                $main = $element::RootElement.FindFirst([Windows.Automation.TreeScope]::Children, $matchPid)
                if ($null -eq $main) { throw 'No accessible process window' }
                $handle = [IntPtr]::new($main.Current.NativeWindowHandle)
            }
            $entries = [AccessibleControls]::List($handle, $process.Id)
            [Console]::Write((ConvertTo-Json -InputObject $entries.ToArray() -Depth 3 -Compress))
        } else {
            $item = $request.value
            [AccessibleControls]::Invoke($process.Id,$item.WindowHandle,$item.ChildPath,$item.Name,$item.Role)
            [Console]::Write('true')
        }
        exit 0
    }
    $ae = [Windows.Automation.AutomationElement]
    $scope = [Windows.Automation.TreeScope]
    $condition = [Windows.Automation.PropertyCondition]::new($ae::ProcessIdProperty, [int]$process.Id)
    $windows = $ae::RootElement.FindAll($scope::Children, $condition)
    if (-not $windows.Count) { throw 'No accessible top-level windows for this process' }
    $matches = [Collections.ArrayList]::new()
    foreach ($win in $windows) {
        if ($request.selector.window -and $win.Current.Name -cne $request.selector.window) { continue }
        foreach ($el in $win.FindAll($scope::Subtree, $condition)) {
            $current = $el.Current
            if ($current.IsPassword) { continue }
            $typeName = $current.ControlType.ProgrammaticName.Replace('ControlType.', '')
            if ($request.selector.name -and $request.selector.name -cne $current.Name) { continue }
            if ($request.selector.automation_id -and $request.selector.automation_id -cne $current.AutomationId) { continue }
            if ($request.selector.control_type -and $request.selector.control_type -cne $typeName) { continue }
            if ($request.action -eq 'list') {
                $item = [ordered]@{window=$win.Current.Name; name=$current.Name; automation_id=$current.AutomationId
                    control_type=$typeName; enabled=$current.IsEnabled
                    patterns=@($el.GetSupportedPatterns() | ForEach-Object { $_.ProgrammaticName.Split('.')[0] })}
                [void]$matches.Add($item)
            } else { [void]$matches.Add($el) }
        }
    }
    if ($request.action -eq 'list') {
        [Console]::Write((ConvertTo-Json -InputObject $matches.ToArray() -Depth 5 -Compress))
        exit 0
    }
    if ($matches.Count -ne 1) { throw "Selector matched $($matches.Count) controls, expected one" }
    $target = $matches[0]
    if (-not $target.Current.IsEnabled) { throw 'The selected control is disabled' }
    switch ($request.action) {
        'invoke' { $target.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke() }
        'select' { $target.GetCurrentPattern([Windows.Automation.SelectionItemPattern]::Pattern).Select() }
        'expand' { $target.GetCurrentPattern([Windows.Automation.ExpandCollapsePattern]::Pattern).Expand() }
        'collapse' { $target.GetCurrentPattern([Windows.Automation.ExpandCollapsePattern]::Pattern).Collapse() }
        'toggle' { $target.GetCurrentPattern([Windows.Automation.TogglePattern]::Pattern).Toggle() }
        'set_value' { $target.GetCurrentPattern([Windows.Automation.ValuePattern]::Pattern).SetValue($request.value) }
        default { throw 'Unknown UI Automation action' }
    }
    [Console]::Write('true')
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}
