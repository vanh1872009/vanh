--[[
  heartbeat.lua — Cập nhật trạng thái mỗi giây cho SafeRBX Manager
  Đặt tệp này vào: <thư mục executor>/autoexec/heartbeat.lua
]]

if not game:IsLoaded() then
    game.Loaded:Wait()
end

local HttpService = game:GetService("HttpService")
local Players = game:GetService("Players")
local lp = Players.LocalPlayer or Players.PlayerAdded:Wait()

local FILE_NAME = "heartbeat.json"
local currentStatus = ""

local function sanitize(text)
    if type(text) ~= "string" then
        return ""
    end
    local cleaned = text:gsub("[%c]", " ")
    if #cleaned > 160 then
        cleaned = cleaned:sub(1, 160)
    end
    return cleaned
end

getgenv().SafeRBXSetStatus = function(text)
    if text == nil then
        currentStatus = ""
    else
        currentStatus = sanitize(tostring(text))
    end
end

local function writeHeartbeat(isAlive)
    if type(writefile) ~= "function" then
        return
    end
    local data = { accounts = {} }
    if type(readfile) == "function" then
        local ok, raw = pcall(readfile, FILE_NAME)
        if ok and type(raw) == "string" and #raw > 0 and #raw < 1048576 then
            local dok, decoded = pcall(function()
                return HttpService:JSONDecode(raw)
            end)
            if dok and type(decoded) == "table" and type(decoded.accounts) == "table" then
                data = decoded
            end
        end
    end

    data.accounts[lp.Name] = {
        ts = os.time(),
        place = tostring(game.PlaceId),
        job = tostring(game.JobId),
        alive = isAlive,
        status = currentStatus,
    }

    pcall(function()
        writefile(FILE_NAME, HttpService:JSONEncode(data))
    end)
end

Players.PlayerRemoving:Connect(function(plr)
    if plr == lp then
        writeHeartbeat(false)
    end
end)

while true do
    writeHeartbeat(true)
    task.wait(1)
end
