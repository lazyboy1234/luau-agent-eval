--!strict
return function(store: DataStore, key: string)
    return store:GetAsync(key)
end
