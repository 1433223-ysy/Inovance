param(
    [Parameter(Mandatory=$true)][string]$Install,
    [string]$Filter = '*'
)

# Windows PowerShell 5.1, metadata-only reflection. No vendor code is invoked.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath $Install).Path
$resolve = [ResolveEventHandler]{
    param($sender, $eventArgs)
    $identity = [Reflection.AssemblyName]::new($eventArgs.Name)
    $local = Join-Path $root ($identity.Name + '.dll')
    if (Test-Path -LiteralPath $local) {
        return [Reflection.Assembly]::ReflectionOnlyLoadFrom($local)
    }
    return [Reflection.Assembly]::ReflectionOnlyLoad($eventArgs.Name)
}
$domain = [AppDomain]::CurrentDomain
$domain.add_ReflectionOnlyAssemblyResolve($resolve)
try {
    foreach ($module in 'Inovance.InoRobotLab.UI.IPresenter', 'Inovance.InoRobotLab.BLL.ICore', 'InoFieldBus.IBusiness') {
        $assembly = [Reflection.Assembly]::ReflectionOnlyLoadFrom((Join-Path $root ($module + '.dll')))
        foreach ($type in $assembly.GetExportedTypes()) {
            if (-not $type.IsInterface -or $type.FullName -notlike $Filter) { continue }
            foreach ($method in $type.GetMethods()) {
                [pscustomobject]@{Module=$module; Interface=$type.FullName; Member=$method.ToString()}
            }
        }
    }
} finally {
    $domain.remove_ReflectionOnlyAssemblyResolve($resolve)
}
