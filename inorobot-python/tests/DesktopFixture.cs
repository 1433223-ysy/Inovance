using System;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Threading;
class Fixture {
    [STAThread] static void Main() {
        var app = new Application();
        var button = new Button {Content="Fixture action"};
        AutomationProperties.SetAutomationId(button, "FixtureAction");
        int actions = 0;
        button.Click += (a,b) => button.Content = (++actions == 1) ? "Fixture completed" : "Fixture repeated";
        var win = new Window { Content=button, Title="Inorobot fixture", ShowInTaskbar=false,
            WindowStartupLocation=WindowStartupLocation.Manual, Left=-12000, Top=-12000, Width=180, Height=70 };
        var timer = new DispatcherTimer {Interval=TimeSpan.FromSeconds(60)};
        timer.Tick += (a,b) => app.Shutdown();
        timer.Start();
        app.Run(win);
    }
}
