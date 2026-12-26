--!strict
local store = game:GetService("DataStoreService"):GetDataStore("Settings")
local function flush()
    local ok, err = pcall(function() store:SetAsync("Theme", "Blue") end)
    if not ok then warn(err) end
end
game:BindToClose(flush)
return flush
