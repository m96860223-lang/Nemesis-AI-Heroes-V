using System;
using System.IO;
using System.Drawing;
using System.Windows.Forms;
using System.Text;
using System.Runtime.InteropServices;
using System.Threading;

[assembly:System.Reflection.AssemblyTitle("Nemesis AI")]
[assembly:System.Reflection.AssemblyVersion("0.6.0.0")]
[assembly:System.Reflection.AssemblyFileVersion("0.6.0.0")]
[assembly:System.Reflection.AssemblyInformationalVersion("0.6.0")]

sealed class Setup : Form
{
    const string Title="Nemesis AI 0.6.0";
    readonly TextBox folder=new TextBox();
    readonly Label status=new Label();
    [DllImport("kernel32.dll")] static extern bool AttachConsole(uint id);
    [STAThread]
    static int Main(string[] args)
    {
        Thread.CurrentThread.CurrentCulture=System.Globalization.CultureInfo.InvariantCulture;
        if(args.Length>0) {
            AttachConsole(0xffffffff);
            try {
                if(args.Length!=2) throw new ArgumentException("NemesisSetup.exe install|verify|uninstall|inspect \"GAME_FOLDER\"");
                Say(Package.Run(args[0].ToLowerInvariant(),args[1]));
                return 0;
            } catch(Exception e) { Say(e.Message); return 1; }
        }
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new Setup());
        return 0;
    }
    static void Say(string text)
    {
        try {
            var bytes=Encoding.UTF8.GetBytes(text+Environment.NewLine);
            var output=Console.OpenStandardOutput();
            output.Write(bytes,0,bytes.Length);
            output.Flush();
        } catch(IOException) {}
    }
    void Add(Control c,string text,int x,int y,int w,int h)
    {
        c.Text=text; c.SetBounds(x,y,w,h); Controls.Add(c);
    }
    Setup()
    {
        Text=Title;
        Font=new Font("Segoe UI",10F);
        ClientSize=new Size(650,347);
        FormBorderStyle=FormBorderStyle.FixedDialog;
        MaximizeBox=false;
        StartPosition=FormStartPosition.CenterScreen;
        AutoScaleMode=AutoScaleMode.Dpi;
        var title=new Label {Font=new Font("Segoe UI",15F,FontStyle.Bold)};
        Add(title,"Heroes V   /   Повелители Орды 3.1",22,18,605,38);
        Add(new Label(),"Закройте игру и выберите её корневую папку с каталогом data.",24,65,608,28);
        string suggested=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86),
            "Nival Interactive","Heroes of Might and Magic V - Tribes of the East");
        Add(folder,Directory.Exists(suggested)?suggested:"",24,97,487,30);
        var choose=new Button();
        Add(choose,"Обзор…",520,95,105,30);
        choose.Click+=delegate {
            using(var browse=new FolderBrowserDialog()) {
                browse.Description="Выберите папку установленной игры";
                browse.ShowNewFolderButton=false;
                if(Directory.Exists(folder.Text)) browse.SelectedPath=folder.Text;
                if(browse.ShowDialog(this)==DialogResult.OK) folder.Text=browse.SelectedPath;
            }
        };
        Add(new Label(),"Для одиночной игры на A2M4 и A2M13. Игрок 1 — человек, игрок 2 — ИИ.\nПосле установки начните новую партию. Удаление сохраняет резервную копию.",24,142,608,50);
        ActionButton("Установить / обновить","install",24,220);
        ActionButton("Проверить","verify",255,164);
        ActionButton("Удалить мод","uninstall",430,195);
        Add(status,"Установка меняет только собственный мод в UserMODs. Резервные копии хранятся в NemesisBackups.",24,254,600,89);
    }
    void ActionButton(string caption,string action,int x,int w)
    {
        var b=new Button();
        Add(b,caption,x,201,w,38);
        b.Click+=delegate {
            Enabled=false; UseWaitCursor=true;
            try {
                status.Text="Проверка файлов…"; status.Refresh();
                status.Text=Package.Run(action,folder.Text.Trim().Trim('"'));
            } catch(Exception ex) {
                status.Text="Операция отменена.";
                string message=ex.Message;
                if(ex is UnauthorizedAccessException)
                    message+="\nДля этой папки нужны права записи. Проверьте права на папку игры.";
                MessageBox.Show(this,message,Title,MessageBoxButtons.OK,MessageBoxIcon.Warning);
            } finally { Enabled=true; UseWaitCursor=false; }
        };
    }
}
