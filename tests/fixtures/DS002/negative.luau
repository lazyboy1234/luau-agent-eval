--!strict
return function(store: DataStore, key: string, coins: number)
    return pcall(function()
        store:UpdateAsync(key, function(old)
            return (old or 0) + coins
        end)
    end)
end
