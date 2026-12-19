using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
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
        private CancellationTokenSource? _launchCts;
        private int _lastLaunchTick = 0;
        private bool _isRefreshingGrid = false;
        private bool _showPassword = false;

        private DataGridView _grid = null!;
        private TextBox _txtName = null!;
        private TextBox _txtUsername = null!;
        private TextBox _txtPassword = null!;
        private TextBox _txtMainPlace = null!;
        private TextBox _txtSubPlace = null!;
        private TextBox _txtJobId = null!;
        private NumericUpDown _numDelay = null!;
        private Button _btnTogglePass = null!;
        private Button _btnLaunchMain = null!;
        private Button _btnLaunchSub = null!;
        private Button _btnStopLaunch = null!;
        private Label _lblStatus = null!;
        private Label _lblMultiStatus = null!;
        private NotifyIcon? _trayIcon;

        private readonly Color _bgMain = Color.FromArgb(24, 26, 32);
        private readonly Color _bgPanel = Color.FromArgb(34, 38, 47);
        private readonly Color _bgInput = Color.FromArgb(45, 50, 62);
        private readonly Color _fgText = Color.FromArgb(235, 238, 245);
        private readonly Color _fgMuted = Color.FromArgb(155, 162, 178);
        private readonly Color _accentGreen = Color.FromArgb(46, 160, 67);
        private readonly Color _accentBlue = Color.FromArgb(33, 136, 255);
        private readonly Color _accentRed = Color.FromArgb(218, 54, 51);
        private readonly Color _accentAmber = Color.FromArgb(180, 110, 20);
        private readonly Color _accentGray = Color.FromArgb(58, 64, 78);

        public Form1()
        {
            try
            {
                InitializeUi();
                SetupTray();
                EnableMultiInstance();
                LoadAccounts();
            }
            catch (Exception ex)
            {
                MessageBox.Show($"Lỗi khởi tạo giao diện: {ex.Message}", "Lỗi", MessageBoxButtons.OK, MessageBoxIcon.Error);
            }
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
                    _lblMultiStatus.Text = "● ĐA CỬA SỔ: ĐANG BẬT";
                    _lblMultiStatus.ForeColor = Color.FromArgb(74, 222, 128);
                    SetStatus("Sẵn sàng mở nhiều cửa sổ Roblox Player liên tiếp.", _fgMuted);
                }
                else
                {
                    _lblMultiStatus.Text = "● ĐA CỬA SỔ: CẦN ĐÓNG ROBLOX CŨ";
                    _lblMultiStatus.ForeColor = Color.FromArgb(251, 191, 36);
                    SetStatus("Hãy đóng hết Roblox trước khi bật app để mở nhiều cửa sổ không bị đá nhau.", Color.FromArgb(251, 191, 36));
                }
            }
            catch (Exception ex)
            {
                _lblMultiStatus.Text = "● ĐA CỬA SỔ: LỖI";
                _lblMultiStatus.ForeColor = Color.FromArgb(248, 113, 113);
                SetStatus($"Lỗi đa cửa sổ: {ex.Message}", Color.FromArgb(248, 113, 113));
            }
        }

        private void InitializeUi()
        {
            Text = "Roblox Player Multi-Account Launcher";
            Size = new Size(1080, 660);
            MinimumSize = new Size(980, 620);
            StartPosition = FormStartPosition.CenterScreen;
            BackColor = _bgMain;
            ForeColor = _fgText;
            Font = new Font("Segoe UI", 9.5F, FontStyle.Regular);

            var headerPanel = new Panel
            {
                Dock = DockStyle.Top,
                Height = 52,
                BackColor = _bgPanel,
                Padding = new Padding(16, 0, 16, 0)
            };

            var lblTitle = new Label
            {
                Text = "ROBLOX MULTI-ACCOUNT LAUNCHER",
                Font = new Font("Segoe UI", 12F, FontStyle.Bold),
                ForeColor = _fgText,
                AutoSize = true,
                Location = new Point(16, 14)
            };

            _lblMultiStatus = new Label
            {
                Text = "● ĐA CỬA SỔ: ĐANG KHỞI TẠO...",
                Font = new Font("Segoe UI", 9F, FontStyle.Bold),
                ForeColor = _fgMuted,
                AutoSize = true,
                Anchor = AnchorStyles.Top | AnchorStyles.Right,
                Location = new Point(780, 17)
            };
            headerPanel.Controls.Add(lblTitle);
            headerPanel.Controls.Add(_lblMultiStatus);

            var mainPanel = new Panel
            {
                Dock = DockStyle.Fill,
                Padding = new Padding(14)
            };

            _grid = new DataGridView
            {
                Location = new Point(14, 14),
                Size = new Size(1034, 270),
                Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right | AnchorStyles.Bottom,
                BackgroundColor = _bgPanel,
                BorderStyle = BorderStyle.None,
                GridColor = Color.FromArgb(48, 54, 66),
                AutoGenerateColumns = false,
                SelectionMode = DataGridViewSelectionMode.FullRowSelect,
                MultiSelect = true,
                AllowUserToAddRows = false,
                AllowUserToResizeRows = false,
                RowHeadersVisible = false,
                EnableHeadersVisualStyles = false,
                EditMode = DataGridViewEditMode.EditOnEnter,
                RowTemplate = { Height = 30 }
            };

            _grid.ColumnHeadersDefaultCellStyle = new DataGridViewCellStyle
            {
                BackColor = Color.FromArgb(42, 47, 58),
                ForeColor = _fgText,
                Font = new Font("Segoe UI", 9F, FontStyle.Bold),
                Alignment = DataGridViewContentAlignment.MiddleLeft,
                Padding = new Padding(4, 0, 0, 0)
            };
            _grid.ColumnHeadersHeight = 34;

            _grid.DefaultCellStyle = new DataGridViewCellStyle
            {
                BackColor = _bgPanel,
                ForeColor = _fgText,
                SelectionBackColor = Color.FromArgb(45, 78, 128),
                SelectionForeColor = Color.White,
                Padding = new Padding(4, 0, 0, 0)
            };
            _grid.AlternatingRowsDefaultCellStyle = new DataGridViewCellStyle
            {
                BackColor = Color.FromArgb(30, 34, 42)
            };

            _grid.Columns.Add(new DataGridViewCheckBoxColumn { HeaderText = "Chọn", DataPropertyName = "Selected", Width = 58, ReadOnly = false });
            _grid.Columns.Add(new DataGridViewTextBoxColumn { HeaderText = "Tên gợi nhớ", DataPropertyName = "Name", Width = 160, ReadOnly = true });
            _grid.Columns.Add(new DataGridViewTextBoxColumn { HeaderText = "Tên đăng nhập", DataPropertyName = "Username", Width = 185, ReadOnly = true });
            _grid.Columns.Add(new DataGridViewTextBoxColumn { HeaderText = "Mật khẩu", DataPropertyName = "Password", Width = 130, ReadOnly = true });
            _grid.Columns.Add(new DataGridViewTextBoxColumn { HeaderText = "Main PlaceId", DataPropertyName = "MainPlaceId", Width = 140, ReadOnly = true });
            _grid.Columns.Add(new DataGridViewTextBoxColumn { HeaderText = "Sub-Place ID", DataPropertyName = "SubPlaceId", Width = 140, ReadOnly = true });
            _grid.Columns.Add(new DataGridViewTextBoxColumn { HeaderText = "JobId", DataPropertyName = "JobId", AutoSizeMode = DataGridViewAutoSizeColumnMode.Fill, ReadOnly = true });

            _grid.SelectionChanged += (_, _) =>
            {
                if (!_isRefreshingGrid) FillInputsFromSelected();
            };
            _grid.CurrentCellDirtyStateChanged += (_, _) =>
            {
                if (_grid.IsCurrentCellDirty) _grid.CommitEdit(DataGridViewDataErrorContexts.Commit);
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
                if (e.RowIndex >= 0 && _grid.Columns[e.ColumnIndex].DataPropertyName == "Password" && e.Value != null)
                {
                    string val = e.Value.ToString() ?? "";
                    e.Value = val.Length > 0 ? new string('•', Math.Min(val.Length, 10)) : "";
                }
            };

            var bottomPanel = new Panel
            {
                Dock = DockStyle.Bottom,
                Height = 278,
                BackColor = _bgMain,
                Padding = new Padding(14, 6, 14, 10)
            };

            var cardEditor = new Panel
            {
                Location = new Point(14, 4),
                Size = new Size(1034, 134),
                Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right,
                BackColor = _bgPanel
            };

            _txtName = AddStyledInput(cardEditor, "Tên gợi nhớ (VD: Acc 1)", 16, 14, 210);
            _txtUsername = AddStyledInput(cardEditor, "Tên đăng nhập", 242, 14, 230);
            _txtPassword = AddStyledInput(cardEditor, "Mật khẩu", 488, 14, 190);
            _txtPassword.UseSystemPasswordChar = true;

            _btnTogglePass = CreateStyledButton("Hiện", new Point(684, 34), new Size(58, 28), _accentGray);
            _btnTogglePass.Click += (_, _) =>
            {
                _showPassword = !_showPassword;
                _txtPassword.UseSystemPasswordChar = !_showPassword;
                _btnTogglePass.Text = _showPassword ? "Ẩn" : "Hiện";
            };

            var btnCopyUser = CreateStyledButton("Copy User", new Point(756, 34), new Size(124, 28), _accentGray);
            btnCopyUser.Click += (_, _) => CopyToClipboard(_txtUsername.Text, "Tên đăng nhập");

            var btnCopyPass = CreateStyledButton("Copy Pass", new Point(888, 34), new Size(130, 28), _accentGray);
            btnCopyPass.Click += (_, _) => CopyToClipboard(_txtPassword.Text, "Mật khẩu");

            _txtMainPlace = AddStyledInput(cardEditor, "Main PlaceId (Game chính)", 16, 72, 210);
            _txtSubPlace = AddStyledInput(cardEditor, "Sub-Place ID (Map nhỏ)", 242, 72, 230);
            _txtJobId = AddStyledInput(cardEditor, "JobId (tùy chọn)", 488, 72, 254);

            var btnSaveAcc = CreateStyledButton("Lưu / Cập nhật Acc", new Point(756, 92), new Size(154, 30), _accentBlue);
            btnSaveAcc.Click += (_, _) => SaveOrUpdateAccount();

            var btnDeleteAcc = CreateStyledButton("Xóa Acc", new Point(918, 92), new Size(100, 30), _accentRed);
            btnDeleteAcc.Click += (_, _) => DeleteSelectedAccount();

            cardEditor.Controls.AddRange(new Control[] { _btnTogglePass, btnCopyUser, btnCopyPass, btnSaveAcc, btnDeleteAcc });

            var cardActions = new Panel
            {
                Location = new Point(14, 148),
                Size = new Size(1034, 62),
                Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right,
                BackColor = _bgPanel
            };

            _btnLaunchMain = CreateStyledButton("▶ Khởi chạy Main", new Point(14, 10), new Size(165, 42), _accentGreen);
            _btnLaunchMain.Font = new Font("Segoe UI", 9.5F, FontStyle.Bold);
            _btnLaunchMain.Click += (_, _) => StartBatchLaunch(useSubPlace: false);

            _btnLaunchSub = CreateStyledButton("▶ Khởi chạy Map nhỏ", new Point(185, 10), new Size(175, 42), _accentBlue);
            _btnLaunchSub.Font = new Font("Segoe UI", 9.5F, FontStyle.Bold);
            _btnLaunchSub.Click += (_, _) => StartBatchLaunch(useSubPlace: true);

            _btnStopLaunch = CreateStyledButton("■ Dừng", new Point(366, 10), new Size(76, 42), _accentAmber);
            _btnStopLaunch.Font = new Font("Segoe UI", 9F, FontStyle.Bold);
            _btnStopLaunch.Enabled = false;
            _btnStopLaunch.Click += (_, _) => StopBatchLaunch();

            var lblDelay = new Label
            {
                Text = "Trễ (s):",
                ForeColor = _fgMuted,
                AutoSize = true,
                Location = new Point(450, 22)
            };
            _numDelay = new NumericUpDown
            {
                Location = new Point(500, 18),
                Size = new Size(54, 28),
                Minimum = 1,
                Maximum = 20,
                DecimalPlaces = 1,
                Increment = 0.5M,
                Value = 3.5M,
                BackColor = _bgInput,
                ForeColor = _fgText
            };

            var btnSelectAll = CreateStyledButton("Chọn tất cả", new Point(564, 12), new Size(96, 38), _accentGray);
            btnSelectAll.Click += (_, _) => SetAllSelected(true);

            var btnUnselectAll = CreateStyledButton("Bỏ chọn", new Point(666, 12), new Size(78, 38), _accentGray);
            btnUnselectAll.Click += (_, _) => SetAllSelected(false);

            var btnToggleRoblox = CreateStyledButton("Ẩn/Hiện Roblox", new Point(750, 12), new Size(116, 38), _accentGray);
            btnToggleRoblox.Click += (_, _) => ToggleRobloxWindows();

            var btnHideApp = CreateStyledButton("Thu xuống Tray", new Point(872, 12), new Size(146, 38), _accentGray);
            btnHideApp.Click += (_, _) => HideToTray();

            cardActions.Controls.AddRange(new Control[]
            {
                _btnLaunchMain, _btnLaunchSub, _btnStopLaunch, lblDelay, _numDelay,
                btnSelectAll, btnUnselectAll, btnToggleRoblox, btnHideApp
            });

            var statusPanel = new Panel
            {
                Location = new Point(14, 218),
                Size = new Size(1034, 48),
                Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right,
                BackColor = Color.FromArgb(20, 22, 27)
            };

            _lblStatus = new Label
            {
                Location = new Point(12, 6),
                Size = new Size(900, 36),
                Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right,
                ForeColor = _fgMuted,
                TextAlign = ContentAlignment.MiddleLeft,
                Text = "Sẵn sàng."
            };

            var btnOpenFolder = CreateStyledButton("Thư mục App", new Point(920, 10), new Size(102, 28), _accentGray);
            btnOpenFolder.Anchor = AnchorStyles.Top | AnchorStyles.Right;
            btnOpenFolder.Click += (_, _) =>
            {
                try
                {
                    Process.Start(new ProcessStartInfo
                    {
                        FileName = AppDomain.CurrentDomain.BaseDirectory,
                        UseShellExecute = true
                    });
                }
                catch { }
            };

            statusPanel.Controls.Add(_lblStatus);
            statusPanel.Controls.Add(btnOpenFolder);

            bottomPanel.Controls.Add(cardEditor);
            bottomPanel.Controls.Add(cardActions);
            bottomPanel.Controls.Add(statusPanel);

            mainPanel.Controls.Add(_grid);
            Controls.Add(mainPanel);
            Controls.Add(bottomPanel);
            Controls.Add(headerPanel);
        }

        private TextBox AddStyledInput(Control parent, string labelText, int x, int y, int width)
        {
            var lbl = new Label
            {
                Text = labelText,
                Location = new Point(x, y),
                Size = new Size(width, 18),
                ForeColor = _fgMuted,
                Font = new Font("Segoe UI", 8.5F, FontStyle.Regular)
            };
            var txt = new TextBox
            {
                Location = new Point(x, y + 20),
                Size = new Size(width, 28),
                BackColor = _bgInput,
                ForeColor = _fgText,
                BorderStyle = BorderStyle.FixedSingle
            };
            parent.Controls.Add(lbl);
            parent.Controls.Add(txt);
            return txt;
        }

        private Button CreateStyledButton(string text, Point location, Size size, Color backColor)
        {
            var btn = new Button
            {
                Text = text,
                Location = location,
                Size = size,
                BackColor = backColor,
                ForeColor = Color.White,
                FlatStyle = FlatStyle.Flat,
                Cursor = Cursors.Hand
            };
            btn.FlatAppearance.BorderSize = 0;
            return btn;
        }

        private void CopyToClipboard(string text, string label)
        {
            if (string.IsNullOrEmpty(text))
            {
                SetStatus($"Chưa có {label} để copy.", Color.FromArgb(251, 191, 36));
                return;
            }
            SetClipboardSafe(text);
            SetStatus($"Đã copy {label} (bấm Ctrl+V để dán vào Roblox Player).", Color.FromArgb(74, 222, 128));
        }

        private void SetClipboardSafe(string text)
        {
            try
            {
                if (InvokeRequired)
                {
                    Invoke(() => SetClipboardSafe(text));
                    return;
                }
                Clipboard.SetText(text);
            }
            catch { }
        }

        private void SetAllSelected(bool selected)
        {
            foreach (var acc in _accounts) acc.Selected = selected;
            SaveAccountsToDisk();
            RefreshGrid();
            SetStatus(selected ? "Đã chọn tất cả tài khoản." : "Đã bỏ chọn tất cả tài khoản.", _fgMuted);
        }

        private void SetupTray()
        {
            try
            {
                var menu = new ContextMenuStrip();
                menu.Items.Add("Hiện App", null, (_, _) => ShowFromTray());
                menu.Items.Add("Ẩn App", null, (_, _) => HideToTray());
                menu.Items.Add("Ẩn / Hiện Cửa sổ Roblox", null, (_, _) => ToggleRobloxWindows());
                menu.Items.Add(new ToolStripSeparator());
                menu.Items.Add("Thoát hẳn", null, (_, _) =>
                {
                    StopBatchLaunch();
                    if (_trayIcon != null) _trayIcon.Visible = false;
                    Application.Exit();
                });

                _trayIcon = new NotifyIcon
                {
                    Icon = SystemIcons.Application,
                    Text = "Roblox Player Multi-Account Launcher",
                    ContextMenuStrip = menu,
                    Visible = true
                };
                _trayIcon.DoubleClick += (_, _) => ShowFromTray();
            }
            catch
            {
                _trayIcon = null;
            }
        }

        private void HideToTray()
        {
            Hide();
            try
            {
                _trayIcon?.ShowBalloonTip(1500, "Roblox Manager", "App đã thu gọn xuống khay hệ thống. Nhấp đúp biểu tượng để mở lại.", ToolTipIcon.Info);
            }
            catch { }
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
                SetStatus("Không tìm thấy cửa sổ RobloxPlayerBeta nào đang chạy.", _fgMuted);
                return;
            }

            IntPtr firstHandle = procs.FirstOrDefault(p => p.MainWindowHandle != IntPtr.Zero)?.MainWindowHandle ?? IntPtr.Zero;
            if (firstHandle == IntPtr.Zero)
            {
                SetStatus("Đã thấy tiến trình Roblox nhưng chưa có cửa sổ chính.", _fgMuted);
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
                ? $"Đã ẨN {procs.Length} cửa sổ Roblox Player."
                : $"Đã HIỆN lại {procs.Length} cửa sổ Roblox Player.", Color.FromArgb(96, 165, 250));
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
                SetStatus($"Đã tải {_accounts.Count} tài khoản từ accounts.json.", Color.FromArgb(74, 222, 128));
            }
            catch (Exception ex)
            {
                SetStatus($"Lỗi đọc accounts.json: {ex.Message}", Color.FromArgb(248, 113, 113));
            }
        }

        private void SaveAccountsToDisk()
        {
            try
            {
                var options = new JsonSerializerOptions { WriteIndented = true };
                File.WriteAllText(_storagePath, JsonSerializer.Serialize(_accounts, options));
            }
            catch { }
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
            if (isNew) existing.Selected = true;

            SaveAccountsToDisk();
            RefreshGrid();
            SetStatus($"Đã lưu tài khoản '{existing.Name}'.", Color.FromArgb(74, 222, 128));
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
            SetStatus($"Đã xóa tài khoản '{item.Name}'.", Color.FromArgb(251, 191, 36));
        }

        private void StartBatchLaunch(bool useSubPlace)
        {
            int now = Environment.TickCount;
            if (unchecked(now - _lastLaunchTick) < 350) return;
            _lastLaunchTick = now;

            if (_grid.IsCurrentCellDirty)
            {
                _grid.CommitEdit(DataGridViewDataErrorContexts.Commit);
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

            StopBatchLaunch();
            _launchCts = new CancellationTokenSource();
            var token = _launchCts.Token;
            int delayMs = (int)(_numDelay.Value * 1000);

            _btnStopLaunch.Enabled = true;
            SetStatus($"Bắt đầu khởi chạy {targets.Count} tài khoản...", Color.FromArgb(96, 165, 250));

            _ = Task.Run(async () =>
            {
                try
                {
                    string? robloxExe = FindRobloxPlayerExe();

                    for (int i = 0; i < targets.Count; i++)
                    {
                        token.ThrowIfCancellationRequested();
                        var acc = targets[i];
                        LaunchSingleDirectClient(acc, useSubPlace, robloxExe, i + 1, targets.Count);

                        if (i < targets.Count - 1)
                        {
                            await Task.Delay(delayMs, token);
                        }
                    }

                    if (!token.IsCancellationRequested)
                    {
                        SetStatus($"Hoàn tất mở {targets.Count} tài khoản trên Roblox Player.", Color.FromArgb(74, 222, 128));
                    }
                }
                catch (OperationCanceledException)
                {
                    SetStatus("Đã dừng lượt khởi chạy.", Color.FromArgb(251, 191, 36));
                }
                finally
                {
                    SetStopButtonEnabled(false);
                }
            }, token);
        }

        private void StopBatchLaunch()
        {
            if (_launchCts != null)
            {
                _launchCts.Cancel();
                _launchCts.Dispose();
                _launchCts = null;
            }
            SetStopButtonEnabled(false);
        }

        private void SetStopButtonEnabled(bool enabled)
        {
            if (InvokeRequired)
            {
                Invoke(() => SetStopButtonEnabled(enabled));
                return;
            }
            _btnStopLaunch.Enabled = enabled;
        }

        private void LaunchSingleDirectClient(RobloxAccountItem acc, bool useSubPlace, string? robloxExe, int index, int total)
        {
            string placeId = useSubPlace && !string.IsNullOrWhiteSpace(acc.SubPlaceId)
                ? acc.SubPlaceId.Trim()
                : acc.MainPlaceId.Trim();

            if (!string.IsNullOrWhiteSpace(acc.Username))
            {
                SetClipboardSafe(acc.Username.Trim());
            }

            try
            {
                if (!string.IsNullOrWhiteSpace(placeId))
                {
                    string uri = $"roblox://experiences/start?placeId={Uri.EscapeDataString(placeId)}";
                    if (!string.IsNullOrWhiteSpace(acc.JobId))
                    {
                        uri += $"&gameInstanceId={Uri.EscapeDataString(acc.JobId.Trim())}";
                    }

                    Process.Start(new ProcessStartInfo { FileName = uri, UseShellExecute = true });
                }
                else if (robloxExe != null)
                {
                    Process.Start(new ProcessStartInfo { FileName = robloxExe, UseShellExecute = true });
                }
                else
                {
                    Process.Start(new ProcessStartInfo { FileName = "roblox-player:", UseShellExecute = true });
                }

                SetStatus($"[{index}/{total}] Đã gọi Roblox Player cho '{acc.Name}' (đã copy User: {acc.Username}).", Color.FromArgb(96, 165, 250));
            }
            catch
            {
                if (robloxExe != null)
                {
                    try
                    {
                        Process.Start(new ProcessStartInfo { FileName = robloxExe, UseShellExecute = true });
                        SetStatus($"[{index}/{total}] Đã mở trực tiếp RobloxPlayerBeta.exe cho '{acc.Name}'.", Color.FromArgb(96, 165, 250));
                        return;
                    }
                    catch { }
                }
                SetStatus("Không tìm thấy Roblox Player (hãy kiểm tra lại bản desktop cài trên máy).", Color.FromArgb(248, 113, 113));
            }
        }

        private static string? FindRobloxPlayerExe()
        {
            string localAppData = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            string versionsDir = Path.Combine(localAppData, "Roblox", "Versions");
            if (!Directory.Exists(versionsDir)) return null;

            return Directory.GetDirectories(versionsDir)
                .Select(d => Path.Combine(d, "RobloxPlayerBeta.exe"))
                .Where(File.Exists)
                .OrderByDescending(File.GetLastWriteTimeUtc)
                .FirstOrDefault();
        }

        private void SetStatus(string text, Color color)
        {
            try
            {
                if (IsDisposed || Disposing) return;
                if (InvokeRequired)
                {
                    Invoke(() => SetStatus(text, color));
                    return;
                }
                _lblStatus.Text = text;
                _lblStatus.ForeColor = color;
            }
            catch { }
        }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            StopBatchLaunch();
            try { _singletonMutex?.ReleaseMutex(); } catch { }
            _singletonMutex?.Dispose();
            _singletonEvent?.Dispose();
            if (_trayIcon != null)
            {
                _trayIcon.Visible = false;
                _trayIcon.Dispose();
            }
            base.OnFormClosing(e);
        }

        private const int SW_HIDE = 0;
        private const int SW_SHOW = 5;

        [DllImport("user32.dll")]
        private static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);

        [DllImport("user32.dll")]
        private static extern bool IsWindowVisible(IntPtr hWnd);
    }
}
