using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Threading;
using System.Windows.Forms;

namespace RobloxAccountManager
{
    public class RobloxAccountItem
    {
        public string Name { get; set; } = "";
        public string Username { get; set; } = "";
        public string Password { get; set; } = "";
        public string MainPlaceId { get; set; } = "";
        public string SubPlaceId { get; set; } = "";
        public string JobId { get; set; } = "";
    }

    public partial class Form1 : Form
    {
        private readonly string _storagePath = Path.Combine(
            AppDomain.CurrentDomain.BaseDirectory, "accounts.json");

        private List<RobloxAccountItem> _accounts = new();
        private Mutex? _singletonMutex;
        private EventWaitHandle? _singletonEvent;

        private DataGridView _grid = null!;
        private TextBox _txtName = null!;
        private TextBox _txtUsername = null!;
        private TextBox _txtPassword = null!;
        private TextBox _txtMainPlace = null!;
        private TextBox _txtSubPlace = null!;
        private TextBox _txtJobId = null!;
        private NotifyIcon _trayIcon = null!;
        private Label _lblStatus = null!;

        public Form1()
        {
            InitializeUi();
            SetupTray();
            EnableMultiInstance();
            LoadAccounts();
        }

        private void EnableMultiInstance()
        {
            try
            {
                _singletonMutex = new Mutex(true, "ROBLOX_singletonMutex", out bool createdMutex);
                _singletonEvent = new EventWaitHandle(
                    false, EventResetMode.ManualReset, "ROBLOX_singletonEvent", out bool createdEvent);

                if (createdMutex && createdEvent)
                {
                    SetStatus("Đa cửa sổ Roblox: ĐANG BẬT (có thể mở nhiều tab Roblox cùng lúc).", Color.DarkGreen);
                }
                else
                {
                    SetStatus("Cảnh báo: Hãy đóng hết Roblox đang mở trước khi bật app để mở nhiều tab không bị lỗi.", Color.DarkOrange);
                }
            }
            catch (Exception ex)
            {
                SetStatus($"Lỗi khởi tạo đa cửa sổ: {ex.Message}", Color.Red);
            }
        }

        private void InitializeUi()
        {
            Text = "Roblox Multi-Account Launcher (Ẩn danh từng phiên)";
            Size = new Size(980, 590);
            StartPosition = FormStartPosition.CenterScreen;

            _grid = new DataGridView
            {
                Location = new Point(15, 15),
                Size = new Size(935, 270),
                AutoGenerateColumns = false,
                SelectionMode = DataGridViewSelectionMode.FullRowSelect,
                MultiSelect = false,
                AllowUserToAddRows = false,
                ReadOnly = true
            };

            _grid.Columns.Add(new DataGridViewTextBoxColumn { HeaderText = "Tên gợi nhớ", DataPropertyName = "Name", Width = 150 });
            _grid.Columns.Add(new DataGridViewTextBoxColumn { HeaderText = "Tên đăng nhập", DataPropertyName = "Username", Width = 170 });
            _grid.Columns.Add(new DataGridViewTextBoxColumn { HeaderText = "Mật khẩu", DataPropertyName = "Password", Width = 130 });
            _grid.Columns.Add(new DataGridViewTextBoxColumn { HeaderText = "Main PlaceId", DataPropertyName = "MainPlaceId", Width = 130 });
            _grid.Columns.Add(new DataGridViewTextBoxColumn { HeaderText = "Sub-Place ID", DataPropertyName = "SubPlaceId", Width = 130 });
            _grid.Columns.Add(new DataGridViewTextBoxColumn { HeaderText = "JobId", DataPropertyName = "JobId", Width = 170 });
            _grid.SelectionChanged += (_, _) => FillInputsFromSelected();

            // Ẩn mật khẩu hiển thị trên bảng DataGridView
            _grid.CellFormatting += (_, e) =>
            {
                if (_grid.Columns[e.ColumnIndex].DataPropertyName == "Password" && e.Value != null)
                {
                    string val = e.Value.ToString() ?? "";
                    e.Value = val.Length > 0 ? new string('•', Math.Min(val.Length, 10)) : "";
                }
            };

            int y1 = 300;
            _txtName = AddLabeledBox("Tên gợi nhớ (VD: Acc 1):", 15, y1, 210);
            _txtUsername = AddLabeledBox("Tên đăng nhập Roblox:", 240, y1, 230);
            _txtPassword = AddLabeledBox("Mật khẩu:", 485, y1, 220);
            _txtPassword.UseSystemPasswordChar = true;

            var btnCopyUser = new Button { Text = "Copy User", Location = new Point(720, y1 + 19), Size = new Size(105, 28) };
            btnCopyUser.Click += (_, _) => CopyToClipboard(_txtUsername.Text, "Tên đăng nhập");

            var btnCopyPass = new Button { Text = "Copy Pass", Location = new Point(835, y1 + 19), Size = new Size(115, 28) };
            btnCopyPass.Click += (_, _) => CopyToClipboard(_txtPassword.Text, "Mật khẩu");

            int y2 = 360;
            _txtMainPlace = AddLabeledBox("Main PlaceId (Game chính):", 15, y2, 210);
            _txtSubPlace = AddLabeledBox("Sub-Place ID (Map nhỏ):", 240, y2, 230);
            _txtJobId = AddLabeledBox("JobId (tùy chọn):", 485, y2, 220);

            var btnSaveAcc = new Button { Text = "Lưu / Cập nhật Acc", Location = new Point(720, y2 + 18), Size = new Size(125, 32) };
            btnSaveAcc.Click += (_, _) => SaveOrUpdateAccount();

            var btnDeleteAcc = new Button { Text = "Xóa Acc", Location = new Point(855, y2 + 18), Size = new Size(95, 32) };
            btnDeleteAcc.Click += (_, _) => DeleteSelectedAccount();

            int y3 = 425;
            var btnLaunchFresh = new Button
            {
                Text = "Khởi chạy (Tab sạch chưa đăng nhập)",
                Location = new Point(15, y3),
                Size = new Size(255, 44),
                BackColor = Color.FromArgb(46, 125, 50),
                ForeColor = Color.White,
                FlatStyle = FlatStyle.Flat
            };
            btnLaunchFresh.Click += (_, _) => LaunchFreshSession(useSubPlace: false);

            var btnLaunchSub = new Button
            {
                Text = "Khởi chạy -> Map nhỏ (SubPlace)",
                Location = new Point(280, y3),
                Size = new Size(235, 44),
                BackColor = Color.FromArgb(21, 101, 192),
                ForeColor = Color.White,
                FlatStyle = FlatStyle.Flat
            };
            btnLaunchSub.Click += (_, _) => LaunchFreshSession(useSubPlace: true);

            var btnHideApp = new Button
            {
                Text = "Ẩn App xuống Tray",
                Location = new Point(525, y3),
                Size = new Size(150, 44)
            };
            btnHideApp.Click += (_, _) => HideToTray();

            var btnToggleRobloxWindows = new Button
            {
                Text = "Ẩn / Hiện Cửa sổ Roblox",
                Location = new Point(685, y3),
                Size = new Size(180, 44)
            };
            btnToggleRobloxWindows.Click += (_, _) => ToggleRobloxWindows();

            _lblStatus = new Label
            {
                Location = new Point(15, 485),
                Size = new Size(935, 55),
                Font = new Font("Segoe UI", 9.5F),
                Text = "Sẵn sàng."
            };

            Controls.AddRange(new Control[]
            {
                _grid, btnCopyUser, btnCopyPass, btnSaveAcc, btnDeleteAcc,
                btnLaunchFresh, btnLaunchSub, btnHideApp, btnToggleRobloxWindows,
                _lblStatus
            });
        }

        private TextBox AddLabeledBox(string labelText, int x, int y, int width)
        {
            var lbl = new Label { Text = labelText, Location = new Point(x, y), Size = new Size(width, 20) };
            var txt = new TextBox { Location = new Point(x, y + 20), Size = new Size(width, 26) };
            Controls.Add(lbl);
            Controls.Add(txt);
            return txt;
        }

        private void CopyToClipboard(string text, string label)
        {
            if (string.IsNullOrEmpty(text))
            {
                SetStatus($"Chưa có {label} để copy.", Color.DarkOrange);
                return;
            }
            Clipboard.SetText(text);
            SetStatus($"Đã copy {label} vào bộ nhớ tạm (bấm Ctrl+V để dán).", Color.DarkGreen);
        }

        private void SetupTray()
        {
            var menu = new ContextMenuStrip();
            menu.Items.Add("Hiện App", null, (_, _) => ShowFromTray());
            menu.Items.Add("Ẩn App", null, (_, _) => HideToTray());
            menu.Items.Add("Ẩn / Hiện Cửa sổ Roblox", null, (_, _) => ToggleRobloxWindows());
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add("Thoát hẳn", null, (_, _) =>
            {
                _trayIcon.Visible = false;
                Application.Exit();
            });

            _trayIcon = new NotifyIcon
            {
                Icon = SystemIcons.Application,
                Text = "Roblox Multi-Account Launcher",
                ContextMenuStrip = menu,
                Visible = true
            };
            _trayIcon.DoubleClick += (_, _) => ShowFromTray();
        }

        private void HideToTray()
        {
            Hide();
            _trayIcon.ShowBalloonTip(1500, "Roblox Manager", "App đã ẩn xuống khay hệ thống. Nhấp đúp biểu tượng để mở lại.", ToolTipIcon.Info);
        }

        private void ShowFromTray()
        {
            Show();
            WindowState = FormWindowState.Normal;
            Activate();
        }

        private void ToggleRobloxWindows()
        {
            var procs = Process.GetProcessesByName("RobloxPlayerBeta");
            if (procs.Length == 0)
            {
                SetStatus("Không tìm thấy cửa sổ RobloxPlayerBeta nào đang chạy.", Color.DimGray);
                return;
            }

            IntPtr firstHandle = procs.FirstOrDefault(p => p.MainWindowHandle != IntPtr.Zero)?.MainWindowHandle ?? IntPtr.Zero;
            if (firstHandle == IntPtr.Zero)
            {
                SetStatus("Đã thấy tiến trình Roblox nhưng chưa có cửa sổ chính.", Color.DimGray);
                return;
            }

            bool currentlyVisible = IsWindowVisible(firstHandle);
            int swCmd = currentlyVisible ? SW_HIDE : SW_SHOW;

            foreach (var p in procs)
            {
                if (p.MainWindowHandle != IntPtr.Zero)
                {
                    ShowWindow(p.MainWindowHandle, swCmd);
                }
            }

            SetStatus(currentlyVisible
                ? $"Đã ẨN {procs.Length} cửa sổ Roblox."
                : $"Đã HIỆN lại {procs.Length} cửa sổ Roblox.", Color.DarkSlateBlue);
        }

        private void LoadAccounts()
        {
            if (!File.Exists(_storagePath))
            {
                _accounts = new List<RobloxAccountItem>();
                RefreshGrid();
                return;
            }

            try
            {
                string json = File.ReadAllText(_storagePath);
                _accounts = JsonSerializer.Deserialize<List<RobloxAccountItem>>(json) ?? new();
                RefreshGrid();
                SetStatus($"Đã tải {_accounts.Count} tài khoản từ accounts.json.", Color.DarkGreen);
            }
            catch (Exception ex)
            {
                SetStatus($"Lỗi đọc accounts.json: {ex.Message}", Color.Red);
            }
        }

        private void SaveAccountsToDisk()
        {
            var options = new JsonSerializerOptions { WriteIndented = true };
            File.WriteAllText(_storagePath, JsonSerializer.Serialize(_accounts, options));
        }

        private void RefreshGrid()
        {
            _grid.DataSource = null;
            _grid.DataSource = _accounts;
        }

        private void FillInputsFromSelected()
        {
            if (_grid.CurrentRow?.DataBoundItem is not RobloxAccountItem item) return;
            _txtName.Text = item.Name;
            _txtUsername.Text = item.Username;
            _txtPassword.Text = item.Password;
            _txtMainPlace.Text = item.MainPlaceId;
            _txtSubPlace.Text = item.SubPlaceId;
            _txtJobId.Text = item.JobId;
        }

        private void SaveOrUpdateAccount()
        {
            string name = _txtName.Text.Trim();
            if (string.IsNullOrEmpty(name))
            {
                MessageBox.Show("Vui lòng nhập Tên gợi nhớ cho tài khoản.", "Thiếu thông tin", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }

            var existing = _accounts.FirstOrDefault(a =>
                string.Equals(a.Name, name, StringComparison.OrdinalIgnoreCase));

            if (existing == null)
            {
                existing = new RobloxAccountItem { Name = name };
                _accounts.Add(existing);
            }

            existing.Username = _txtUsername.Text.Trim();
            existing.Password = _txtPassword.Text;
            existing.MainPlaceId = _txtMainPlace.Text.Trim();
            existing.SubPlaceId = _txtSubPlace.Text.Trim();
            existing.JobId = _txtJobId.Text.Trim();

            SaveAccountsToDisk();
            RefreshGrid();
            SetStatus($"Đã lưu tài khoản '{existing.Name}'.", Color.DarkGreen);
        }

        private void DeleteSelectedAccount()
        {
            if (_grid.CurrentRow?.DataBoundItem is not RobloxAccountItem item) return;
            _accounts.Remove(item);
            SaveAccountsToDisk();
            RefreshGrid();
            SetStatus($"Đã xóa tài khoản '{item.Name}'.", Color.DarkOrange);
        }

        private void LaunchFreshSession(bool useSubPlace)
        {
            string placeId = useSubPlace && !string.IsNullOrWhiteSpace(_txtSubPlace.Text)
                ? _txtSubPlace.Text.Trim()
                : _txtMainPlace.Text.Trim();

            string targetUrl = "https://www.roblox.com/login";
            if (!string.IsNullOrWhiteSpace(placeId))
            {
                string gameUrl = $"https://www.roblox.com/games/{placeId}";
                if (!string.IsNullOrWhiteSpace(_txtJobId.Text))
                {
                    gameUrl += $"?gameInstanceId={Uri.EscapeDataString(_txtJobId.Text.Trim())}";
                }
                // Đăng nhập xong sẽ tự chuyển thẳng tới trang game/map
                targetUrl = $"https://www.roblox.com/login?returnUrl={Uri.EscapeDataString(gameUrl)}";
            }

            if (!string.IsNullOrWhiteSpace(_txtUsername.Text))
            {
                Clipboard.SetText(_txtUsername.Text.Trim());
            }

            // Tạo một profile tạm riêng cho mỗi lần bấm để cửa sổ trình duyệt luôn sạch (chưa đăng nhập)
            string tempProfileDir = Path.Combine(
                Path.GetTempPath(), "RobloxLauncherProfiles", Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(tempProfileDir);

            string? browserExe = FindChromiumBrowser();
            try
            {
                if (browserExe != null)
                {
                    Process.Start(new ProcessStartInfo
                    {
                        FileName = browserExe,
                        Arguments = $"--user-data-dir=\"{tempProfileDir}\" --no-first-run --new-window \"{targetUrl}\"",
                        UseShellExecute = false
                    });
                    SetStatus("Đã mở 1 cửa sổ đăng nhập SẠCH mới (đã copy sẵn Tên đăng nhập). Nhập acc/mật khẩu -> Play để vào game!", Color.DarkBlue);
                }
                else
                {
                    // Fallback nếu máy không có Edge/Chrome ở đường dẫn chuẩn
                    Process.Start(new ProcessStartInfo
                    {
                        FileName = targetUrl,
                        UseShellExecute = true
                    });
                    SetStatus("Đã mở trình duyệt mặc định (nên dùng Edge/Chrome để tách phiên sạch).", Color.DarkOrange);
                }
            }
            catch (Exception ex)
            {
                SetStatus($"Không thể mở cửa sổ đăng nhập mới: {ex.Message}", Color.Red);
            }
        }

        private static string? FindChromiumBrowser()
        {
            string[] candidates =
            {
                Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86), @"Microsoft\Edge\Application\msedge.exe"),
                Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), @"Microsoft\Edge\Application\msedge.exe"),
                Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), @"Google\Chrome\Application\chrome.exe"),
                Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86), @"Google\Chrome\Application\chrome.exe"),
                Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), @"Google\Chrome\Application\chrome.exe")
            };

            return candidates.FirstOrDefault(File.Exists);
        }

        private void SetStatus(string text, Color color)
        {
            _lblStatus.Text = text;
            _lblStatus.ForeColor = color;
        }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            _singletonMutex?.ReleaseMutex();
            _singletonMutex?.Dispose();
            _singletonEvent?.Dispose();
            _trayIcon.Dispose();
            base.OnFormClosing(e);
        }

        private const int SW_HIDE = 0;
        private const int SW_SHOW = 5;

        [System.Runtime.InteropServices.DllImport("user32.dll")]
        private static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);

        [System.Runtime.InteropServices.DllImport("user32.dll")]
        private static extern bool IsWindowVisible(IntPtr hWnd);
    }
}
