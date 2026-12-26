--!strict
return function(store: DataStore, key: string)
    return pcall(function() store:SetAsync(key, nil) end)
end
