--!strict
return function(store: DataStore, key: string)
    return pcall(function()
        return store:GetAsync(key)
    end)
end
