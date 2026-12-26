--!strict
return function(store: DataStore, key: string, coins: number)
    return pcall(function()
        store:SetAsync(key, coins)
    end)
end
