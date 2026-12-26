--!strict
return function(store: DataStore, key: string)
    return pcall(function() store:RemoveAsync(key) end)
end
