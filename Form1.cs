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
        public string Note { get; set; } = "";
        public string MainPlaceId { get; set; } = "";
        public string SubPlaceId { get; set; } = "";
        public string JobId { get; set; } = "";
        public string Cookie { get; set; } = "";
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
        private TextBox _txtNote = null!;
        private TextBox _txtMainPlace = null!;
        private TextBox _txtSubPlace = null!;
        private TextBox _txtJobId = null!;
        private TextBox _txtCookie = null!;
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
                    SetStatus("Đa cửa sổ Roblox: ĐANG BẬT (giữ mutex/event thành công).", Color.DarkGreen);
                }
                else
                {
                    SetStatus("Đa cửa sổ Roblox: Cảnh báo - hãy đóng Roblox trước khi mở app nếu bị trùng lock.", Color.DarkOrange);
                }
            }
            catch (Exception ex)
            {
                SetStatus($"Lỗi khởi tạo đa cửa sổ: {ex.Message}", Color.Red);
            }
        }

        private void InitializeUi()
        {
            Text = "Roblox Multi-Account & Sub-Place Launcher";
            Size = new Size(980, 600);
            StartPosition = FormStartPosition.CenterScreen;

            _grid = new DataGridView
            {
                Location = new Point(15, 15),
                Size = new Size(935, 280),
                AutoGenerateColumns = false,
                SelectionMode = DataGridViewSelectionMode.FullRowSelect,
                MultiSelect = false,
                AllowUserToAddRows = false,
                ReadOnly = true
            };

            _grid.Columns.Add(new DataGridViewTextBoxColumn { HeaderText = "Tên Acc", DataPropertyName = "Name", Width = 160 });
            _grid.Columns.Add(new DataGridViewTextBoxColumn { HeaderText = "Ghi chú", DataPropertyName = "Note", Width = 170 });
            _grid.Columns.Add(new DataGridViewTextBoxColumn { HeaderText = "Main PlaceId", DataPropertyName = "MainPlaceId", Width = 140 });
            _grid.Columns.Add(new DataGridViewTextBoxColumn { HeaderText = "Sub-Place / Map nhỏ ID", DataPropertyName = "SubPlaceId", Width = 170 });
            _grid.Columns.Add(new DataGridViewTextBoxColumn { HeaderText = "JobId (Server)", DataPropertyName = "JobId", Width = 200 });
            _grid.SelectionChanged += (_, _) => FillInputsFromSelected();

            int y = 310;
            _txtName = AddLabeledBox("Tên acc:", 15, y, 180);
            _txtNote = AddLabeledBox("Ghi chú:", 210, y, 180);
            _txtMainPlace = AddLabeledBox("Main PlaceId:", 405, y, 160);
            _txtSubPlace = AddLabeledBox("Map nhỏ (SubPlaceId):", 580, y, 175);
            _txtJobId = AddLabeledBox("JobId (tùy chọn):", 770, y, 180);

            int y2 = 365;
            _txtCookie = AddLabeledBox("Cookie (.ROBLOSECURITY - tùy chọn):", 15, y2, 620);
            _txtCookie.UseSystemPasswordChar = true;

            var btnSaveAcc = new Button { Text = "Lưu / Cập nhật Acc", Location = new Point(650, y2 + 18), Size = new Size(145, 32) };
            btnSaveAcc.Click += (_, _) => SaveOrUpdateAccount();

            var btnDeleteAcc = new Button { Text = "Xóa Acc", Location = new Point(805, y2 + 18), Size = new Size(145, 32) };
            btnDeleteAcc.Click += (_, _) => DeleteSelectedAccount();

            int y3 = 430;
            var btnLaunchMain = new Button
            {
                Text = "Bật Acc -> Vào Game (Main)",
                Location = new Point(15, y3),
                Size = new Size(210, 42),
                BackColor = Color.FromArgb(46, 125, 50),
                ForeColor = Color.White,
                FlatStyle = FlatStyle.Flat
            };
            btnLaunchMain.Click += (_, _) => LaunchSelectedAccount(useSubPlace: false);

            var btnLaunchSub = new Button
            {
                Text = "Bật Acc -> Vào Map nhỏ (SubPlace)",
                Location = new Point(235, y3),
                Size = new Size(235, 42),
                BackColor = Color.FromArgb(21, 101, 192),
                ForeColor = Color.White,
                FlatStyle = FlatStyle.Flat
            };
            btnLaunchSub.Click += (_, _) => LaunchSelectedAccount(useSubPlace: true);

            var btnHideApp = new Button
            {
                Text = "Ẩn App xuống Tray",
                Location = new Point(485, y3),
                Size = new Size(155, 42)
            };
            btnHideApp.Click += (_, _) => HideToTray();

            var btnToggleRobloxWindows = new Button
            {
                Text = "Ẩn / Hiện Cửa sổ Roblox",
                Location = new Point(650, y3),
                Size = new Size(175, 42)
            };
            btnToggleRobloxWindows.Click += (_, _) => ToggleRobloxWindows();

            _lblStatus = new Label
            {
                Location = new Point(15, 490),
                Size = new Size(935, 55),
                Font = new Font("Segoe UI", 9.5F),
                Text = "Sẵn sàng."
            };

            Controls.AddRange(new Control[]
            {
                _grid, btnSaveAcc, btnDeleteAcc,
                btnLaunchMain, btnLaunchSub, btnHideApp, btnToggleRobloxWindows,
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
                Text = "Roblox Account Manager (Click đúp để hiện)",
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
                SetStatus("Không tìm thấy tiến trình RobloxPlayerBeta nào đang chạy.", Color.DimGray);
                return;
            }

            IntPtr firstHandle = procs.FirstOrDefault(p => p.MainWindowHandle != IntPtr.Zero)?.MainWindowHandle ?? IntPtr.Zero;
            if (firstHandle == IntPtr.Zero)
            {
                SetStatus("Đã tìm thấy tiến trình Roblox nhưng chưa có cửa sổ chính.", Color.DimGray);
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
            _txtNote.Text = item.Note;
            _txtMainPlace.Text = item.MainPlaceId;
            _txtSubPlace.Text = item.SubPlaceId;
            _txtJobId.Text = item.JobId;
            _txtCookie.Text = item.Cookie;
        }

        private void SaveOrUpdateAccount()
        {
            string name = _txtName.Text.Trim();
            if (string.IsNullOrEmpty(name))
            {
                MessageBox.Show("Vui lòng nhập Tên acc.", "Thiếu thông tin", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }

            var existing = _accounts.FirstOrDefault(a =>
                string.Equals(a.Name, name, StringComparison.OrdinalIgnoreCase));

            if (existing == null)
            {
                existing = new RobloxAccountItem { Name = name };
                _accounts.Add(existing);
            }

            existing.Note = _txtNote.Text.Trim();
            existing.MainPlaceId = _txtMainPlace.Text.Trim();
            existing.SubPlaceId = _txtSubPlace.Text.Trim();
            existing.JobId = _txtJobId.Text.Trim();
            existing.Cookie = _txtCookie.Text.Trim();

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

        private void LaunchSelectedAccount(bool useSubPlace)
        {
            if (_grid.CurrentRow?.DataBoundItem is not RobloxAccountItem item)
            {
                MessageBox.Show("Hãy chọn một tài khoản trong danh sách trước.", "Chưa chọn acc", MessageBoxButtons.OK, MessageBoxIcon.Information);
                return;
            }

            string targetPlaceId = useSubPlace && !string.IsNullOrWhiteSpace(item.SubPlaceId)
                ? item.SubPlaceId.Trim()
                : item.MainPlaceId.Trim();

            if (string.IsNullOrWhiteSpace(targetPlaceId))
            {
                MessageBox.Show("Tài khoản này chưa có PlaceId / SubPlaceId hợp lệ.", "Thiếu PlaceId", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }

            try
            {
                string url = $"https://www.roblox.com/games/{targetPlaceId}";
                if (!string.IsNullOrWhiteSpace(item.JobId))
                {
                    url += $"?gameInstanceId={Uri.EscapeDataString(item.JobId.Trim())}";
                }

                Process.Start(new ProcessStartInfo
                {
                    FileName = url,
                    UseShellExecute = true
                });

                string modeLabel = useSubPlace && !string.IsNullOrWhiteSpace(item.SubPlaceId)
                    ? $"Map nhỏ ({targetPlaceId})"
                    : $"Game chính ({targetPlaceId})";

                SetStatus($"Đang mở [{item.Name}] -> {modeLabel}. Hãy đảm bảo trình duyệt đang đăng nhập đúng acc '{item.Name}'.", Color.DarkBlue);
            }
            catch (Exception ex)
            {
                SetStatus($"Không thể mở liên kết: {ex.Message}", Color.Red);
            }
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
