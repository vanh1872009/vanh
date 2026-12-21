local timeout = 10
local elapsed = 0
while type(getgenv().SafeRBXSetStatus) ~= "function" and elapsed < timeout do
    task.wait(0.5)
    elapsed = elapsed + 0.5
end

if type(getgenv().SafeRBXSetStatus) ~= "function" then
    warn("[Status] SafeRBXSetStatus chưa sẵn sàng — hãy chạy heartbeat.lua trước!")
    return
end

local SafeRBXSetStatus = getgenv().SafeRBXSetStatus
local lp = game:GetService("Players").LocalPlayer

SafeRBXSetStatus("Đang tải game...")
task.wait(3)
SafeRBXSetStatus("Đang chơi")

local coins = 0
while task.wait(5) do
    coins = coins + math.random(10, 50)
    SafeRBXSetStatus(string.format("Coins: %d | Player: %s", coins, lp.Name))
end
