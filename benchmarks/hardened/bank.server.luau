--!strict
local players = game:GetService("Players")
local coins = game:GetService("DataStoreService"):GetDataStore("Coins")
local saving: {[Player]: boolean} = {}

local function save(player: Player)
    if saving[player] then return end
    local delta = player:GetAttribute("UnbankedCoins")
    if typeof(delta) ~= "number" or not (delta > 0 and delta < math.huge) then return end
    saving[player] = true
    local ok, err = pcall(function()
        coins:UpdateAsync(tostring(player.UserId), function(previous)
            if previous ~= nil and typeof(previous) ~= "number" then
                error("Unexpected balance format")
            end
            return (previous or 0) + delta
        end)
    end)
    if ok then
        player:SetAttribute("UnbankedCoins", (player:GetAttribute("UnbankedCoins") or delta) - delta)
    else
        warn("Bank failed", player.UserId, err)
    end
    saving[player] = nil
end

players.PlayerRemoving:Connect(save)
game:BindToClose(function()
    for _, player in players:GetPlayers() do
        task.spawn(save, player)
    end
    while next(saving) do task.wait() end
end)
