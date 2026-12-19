using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace RobloxAccountManager
{
    public class RobloxAccountItem
    {
        public bool Selected { get; set; } = false;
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
        private bool _isLaunchingBatch = false;
        private bool _isRefreshingGrid = false;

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
            Application.SetUnhandledExceptionMode(UnhandledExceptionMode.CatchException);
            Application.ThreadException += (_, args) =>
            {
                SetStatus($"Đã bỏ qua lỗi giao diện: {args.Exception.Message}", Color.DarkOrange);
            };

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
                    SetStatus("Đa cửa sổ Roblox: ĐANG BẬT. Có thể tích chọn nhiều acc để khởi chạy cùng lúc.", Color.DarkGreen);
                }
                else
                {
                    SetStatus("Cảnh báo: Nên đóng hết Roblox trước khi mở app để chạy nhiều acc không bị lỗi.", Color.DarkOrange);
                }
            }
            catch (Exception ex)
            {
                SetStatus($"Lỗi khởi tạo đa cửa sổ: {ex.Message}", Color.Red);
            }
        }

        private void InitializeUi()
        {
            Text = "Roblox Multi-Account Batch Launcher";
            Size = new Size(1010, 610);
            StartPosition = FormStartPosition.CenterScreen;

            _grid = new DataGridView
            {
                Location = new Point(15, 15),
                Size = new Size(965, 275),
                AutoGenerateColumns = false,
                SelectionMode = DataGridViewSelectionMode.FullRowSelect,
                MultiSelect = true,
                AllowUserToAddRows = false,
                EditMode = DataGridViewEditMode.EditOnEnter
            };

            _grid.Columns.Add(new DataGridViewCheckBoxColumn
            {
                HeaderText = "Chọn",
                DataPropertyName = "Selected",
                Width = 60,
                ReadOnly = false
            });
            _grid.Columns.Add(new DataGridViewTextBoxColumn { HeaderText = "Tên gợi nhớ", DataPropertyName = "Name", Width = 145, ReadOnly = true });
            _grid.Columns.Add(new DataGridViewTextBoxColumn { HeaderText = "Tên đăng nhập", DataPropertyName = "Username", Width = 175, ReadOnly = true });
            _grid.Columns.Add(new DataGridViewTextBoxColumn { HeaderText = "Mật khẩu", DataPropertyName = "Password", Width = 125, ReadOnly = true });
            _grid.Columns.Add(new DataGridViewTextBoxColumn { HeaderText = "Main PlaceId", DataPropertyName = "MainPlaceId", Width = 135, ReadOnly = true });
            _grid.Columns.Add(new DataGridViewTextBoxColumn { HeaderText = "Sub-Place ID", DataPropertyName = "SubPlaceId", Width = 135, ReadOnly = true });
            _grid.Columns.Add(new DataGridViewTextBoxColumn { HeaderText = "JobId", DataPropertyName = "JobId", Width = 165, ReadOnly = true });

            _grid.SelectionChanged += (_, _) =>
            {
                if (!_isRefreshingGrid)
                {
                    FillInputsFromSelected();
                }
            };
            _grid.CurrentCellDirtyStateChanged += (_, _) =>
            {
                if (_grid.IsCurrentCellDirty)
                {
                    _grid.CommitEdit(DataGridViewDataErrorContexts.Commit);
                }
            };
            _grid.CellValueChanged += (_, e) =>
            {
                if (!_isRefreshingGrid && e.ColumnIndex == 0 && e.RowIndex >= 0 && e.RowIndex < _accounts.Count)
                {
                    SaveAccountsToDisk();
                }
            };
            _grid.CellFormatting += (_, e) =>
            {
                if (e.RowIndex >= 0 &&
                    _grid.Columns[e.ColumnIndex].DataPropertyName == "Password" &&
                    e.Value != null)
                {
                    string val = e.Value.ToString() ?? "";
                    e.Value = val.Length > 0 ? new string('•', Math.Min(val.Length, 10)) : "";
                }
            };

            int y1 = 302;
            _txtName = AddLabeledBox("Tên gợi nhớ (VD: Acc 1):", 15, y1, 210);
            _txtUsername = AddLabeledBox("Tên đăng nhập đã lưu:", 240, y1, 230);
            _txtPassword = AddLabeledBox("Mật khẩu đã lưu:", 485, y1, 220);
            _txtPassword.UseSystemPasswordChar = true;

            var btnSelectAll = new Button { Text = "Chọn tất cả", Location = new Point(720, y1 + 19), Size = new Size(120, 28) };
            btnSelectAll.Click += (_, _) => SetAllSelected(true);

            var btnUnselectAll = new Button { Text = "Bỏ chọn", Location = new Point(850, y1 + 19), Size = new Size(130, 28) };
            btnUnselectAll.Click += (_, _) => SetAllSelected(false);

            int y2 = 360;
            _txtMainPlace = AddLabeledBox("Main PlaceId (Game chính):", 15, y2, 210);
            _txtSubPlace = AddLabeledBox("Sub-Place ID (Map nhỏ):", 240, y2, 230);
            _txtJobId = AddLabeledBox("JobId (tùy chọn):", 485, y2, 220);

            var btnSaveAcc = new Button { Text = "Lưu / Cập nhật Acc", Location = new Point(720, y2 + 18), Size = new Size(140, 32) };
            btnSaveAcc.Click += (_, _) => SaveOrUpdateAccount();

            var btnDeleteAcc = new Button { Text = "Xóa Acc", Location = new Point(870, y2 + 18), Size = new Size(110, 32) };
            btnDeleteAcc.Click += (_, _) => DeleteSelectedAccount();

            int y3 = 425;
            var btnLaunchSelectedMain = new Button
            {
                Text = "Khởi chạy Acc đã chọn (Main)",
                Location = new Point(15, y3),
                Size = new Size(245, 44),
                BackColor = Color.FromArgb(46, 125, 50),
                ForeColor = Color.White,
                FlatStyle = FlatStyle.Flat
            };
            btnLaunchSelectedMain.Click += async (_, _) => await LaunchSelectedAccountsAsync(useSubPlace: false);

            var btnLaunchSelectedSub = new Button
            {
                Text = "Khởi chạy Acc đã chọn (Map nhỏ)",
                Location = new Point(270, y3),
                Size = new Size(255, 44),
                BackColor = Color.FromArgb(21, 101, 192),
                ForeColor = Color.White,
                FlatStyle = FlatStyle.Flat
            };
            btnLaunchSelectedSub.Click += async (_, _) => await LaunchSelectedAccountsAsync(useSubPlace: true);

            var btnHideApp = new Button
            {
                Text = "Ẩn App xuống Tray",
                Location = new Point(535, y3),
                Size = new Size(155, 44)
            };
            btnHideApp.Click += (_, _) => HideToTray();

            var btnToggleRobloxWindows = new Button
            {
                Text = "Ẩn / Hiện Cửa sổ Roblox",
                Location = new Point(700, y3),
                Size = new Size(185, 44)
            };
            btnToggleRobloxWindows.Click += (_, _) => ToggleRobloxWindows();

            _lblStatus = new Label
            {
                Location = new Point(15, 485),
                Size = new Size(965, 65),
                Font = new Font("Segoe UI", 9.5F),
                Text = "Sẵn sàng."
            };

            Controls.AddRange(new Control[]
            {
                _grid, btnSelectAll, btnUnselectAll, btnSaveAcc, btnDeleteAcc,
                btnLaunchSelectedMain, btnLaunchSelectedSub, btnHideApp, btnToggleRobloxWindows,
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

        private void SetAllSelected(bool selected)
        {
            foreach (var acc in _accounts)
            {
                acc.Selected = selected;
            }
            SaveAccountsToDisk();
            RefreshGrid();
            SetStatus(selected ? "Đã tích chọn tất cả tài khoản." : "Đã bỏ tích chọn tất cả tài khoản.", Color.DarkSlateBlue);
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
                Text = "Roblox Multi-Account Batch Launcher",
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
            _isRefreshingGrid = true;
            try
            {
                _grid.ClearSelection();
                _grid.DataSource = null;
                _grid.DataSource = _accounts.ToList();
            }
            finally
            {
                _isRefreshingGrid = false;
            }
        }

        private void FillInputsFromSelected()
        {
            if (_grid.CurrentRow == null ||
                _grid.CurrentRow.Index < 0 ||
                _grid.CurrentRow.DataBoundItem is not RobloxAccountItem item)
            {
                return;
            }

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

            bool isNew = existing == null;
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
            if (isNew)
            {
                existing.Selected = true;
            }

            SaveAccountsToDisk();
            RefreshGrid();
            SetStatus($"Đã lưu tài khoản '{existing.Name}' (gồm tên đăng nhập & mật khẩu).", Color.DarkGreen);
        }

        private void DeleteSelectedAccount()
        {
            if (_grid.CurrentRow == null ||
                _grid.CurrentRow.Index < 0 ||
                _grid.CurrentRow.DataBoundItem is not RobloxAccountItem item)
            {
                return;
            }

            _accounts.RemoveAll(a => string.Equals(a.Name, item.Name, StringComparison.OrdinalIgnoreCase));
            SaveAccountsToDisk();
            RefreshGrid();
            SetStatus($"Đã xóa tài khoản '{item.Name}'.", Color.DarkOrange);
        }

        private async Task LaunchSelectedAccountsAsync(bool useSubPlace)
        {
            if (_isLaunchingBatch)
            {
                SetStatus("Đang khởi chạy loạt tài khoản, vui lòng đợi hoàn tất...", Color.DarkOrange);
                return;
            }

            List<RobloxAccountItem> targets = _accounts.Where(a => a.Selected).ToList();
            if (targets.Count == 0 &&
                _grid.CurrentRow != null &&
                _grid.CurrentRow.Index >= 0 &&
                _grid.CurrentRow.DataBoundItem is RobloxAccountItem current)
            {
                targets.Add(current);
            }

            if (targets.Count == 0)
            {
                MessageBox.Show("Hãy tích chọn ít nhất 1 tài khoản trong bảng trước khi khởi chạy.", "Chưa chọn acc", MessageBoxButtons.OK, MessageBoxIcon.Information);
                return;
            }

            _isLaunchingBatch = true;
            try
            {
                string? browserExe = FindChromiumBrowser();
                for (int i = 0; i < targets.Count; i++)
                {
                    var acc = targets[i];
                    LaunchSingleAccount(acc, useSubPlace, browserExe, i + 1, targets.Count);
                    if (i < targets.Count - 1)
                    {
                        await Task.Delay(1800);
                    }
                }
            }
            finally
            {
                _isLaunchingBatch = false;
            }
        }

        private void LaunchSingleAccount(RobloxAccountItem acc, bool useSubPlace, string? browserExe, int index, int total)
        {
            string placeId = useSubPlace && !string.IsNullOrWhiteSpace(acc.SubPlaceId)
                ? acc.SubPlaceId.Trim()
                : acc.MainPlaceId.Trim();

            string targetUrl = "https://www.roblox.com/login";
            if (!string.IsNullOrWhiteSpace(placeId))
            {
                string gameUrl = $"https://www.roblox.com/games/{placeId}";
                if (!string.IsNullOrWhiteSpace(acc.JobId))
                {
                    gameUrl += $"?gameInstanceId={Uri.EscapeDataString(acc.JobId.Trim())}";
                }
                targetUrl = $"https://www.roblox.com/login?returnUrl={Uri.EscapeDataString(gameUrl)}";
            }

            if (!string.IsNullOrWhiteSpace(acc.Username))
            {
                Clipboard.SetText(acc.Username.Trim());
            }

            string safeFolder = string.Concat(acc.Name.Select(ch => Path.GetInvalidFileNameChars().Contains(ch) ? '_' : ch));
            if (string.IsNullOrWhiteSpace(safeFolder)) safeFolder = $"acc_{index}";

            string profileDir = Path.Combine(
                AppDomain.CurrentDomain.BaseDirectory, "Profiles", safeFolder);
            Directory.CreateDirectory(profileDir);

            try
            {
                if (browserExe != null)
                {
                    Process.Start(new ProcessStartInfo
                    {
                        FileName = browserExe,
                        Arguments = $"--user-data-dir=\"{profileDir}\" --no-first-run --new-window \"{targetUrl}\"",
                        UseShellExecute = false
                    });
                    SetStatus($"[{index}/{total}] Đã mở cửa sổ riêng cho acc '{acc.Name}' (User: {acc.Username} - đã copy User). Đăng nhập xong sẽ tự vào game.", Color.DarkBlue);
                }
                else
                {
                    Process.Start(new ProcessStartInfo
                    {
                        FileName = targetUrl,
                        UseShellExecute = true
                    });
                    SetStatus($"[{index}/{total}] Đã gọi trình duyệt cho acc '{acc.Name}'.", Color.DarkOrange);
                }
            }
            catch (Exception ex)
            {
                SetStatus($"Lỗi khi khởi chạy acc '{acc.Name}': {ex.Message}", Color.Red);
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
            if (InvokeRequired)
            {
                Invoke(() => SetStatus(text, color));
                return;
            }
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
